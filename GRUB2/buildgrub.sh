#!/bin/bash

set -euo pipefail

VT_GRUB_DIR=$(cd -- "$(dirname -- "$0")" && pwd)
SRC_NAME=grub-2.14
SRC_DIR="$VT_GRUB_DIR/SRC/$SRC_NAME"
MOD_SRC_DIR="$VT_GRUB_DIR/MOD_SRC/$SRC_NAME"
JOBS=${JOBS:-$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)}

# Never silently package the last checkout's EFI when a toolchain is absent.
for tool in gcc aarch64-linux-gnu-gcc loongarch64-linux-gnu-gcc; do
    command -v "$tool" >/dev/null || { echo "Missing $tool" >&2; exit 1; }
done
command -v mips64el-linux-gnuabi64-gcc >/dev/null ||
    command -v mips64el-linux-gnuabi64-gcc-12 >/dev/null ||
    { echo "Missing MIPS64EL compiler" >&2; exit 1; }

rm -rf "$VT_GRUB_DIR/INSTALL" "$VT_GRUB_DIR/SRC" "$VT_GRUB_DIR/NBP" "$VT_GRUB_DIR/PXE"
mkdir -p "$VT_GRUB_DIR/SRC" "$VT_GRUB_DIR/NBP" "$VT_GRUB_DIR/PXE"

/bin/cp -a "$MOD_SRC_DIR" "$SRC_DIR"
cd "$SRC_DIR"

build_target() {
    local label=$1
    shift

    echo "======== build grub2 for $label ==============="
    make distclean >/dev/null 2>&1 || true
    bash ./autogen.sh
    ./configure "$@"
    make -j "$JOBS"
}

# x86_64 UEFI is the current primary target.
build_target x86_64-efi --with-platform=efi --prefix="$VT_GRUB_DIR/INSTALL/"
sh -e install.sh uefi

# i386 BIOS is required for boot.img/core.img generation used by Ventoy2Disk.
build_target i386-pc --target=i386 --with-platform=pc --prefix="$VT_GRUB_DIR/INSTALL/"
sh -e install.sh

# All six targets are required for Qurtoy release materials.
if command -v i686-linux-gnu-gcc >/dev/null 2>&1 || command -v gcc >/dev/null 2>&1; then
    build_target i386-efi --target=i386 --with-platform=efi --prefix="$VT_GRUB_DIR/INSTALL/"
    sh -e install.sh i386efi
fi

if command -v aarch64-linux-gnu-gcc >/dev/null 2>&1; then
    build_target arm64-efi \
        --prefix="$VT_GRUB_DIR/INSTALL/" \
        --target=aarch64 --with-platform=efi \
        --host=x86_64-linux-gnu \
        HOST_CC=x86_64-linux-gnu-gcc \
        BUILD_CC=gcc \
        TARGET_CC=aarch64-linux-gnu-gcc \
        TARGET_OBJCOPY=aarch64-linux-gnu-objcopy \
        TARGET_STRIP=aarch64-linux-gnu-strip \
        TARGET_NM=aarch64-linux-gnu-nm \
        TARGET_RANLIB=aarch64-linux-gnu-ranlib
    sh -e install.sh arm64
fi

if command -v loongarch64-linux-gnu-gcc >/dev/null 2>&1; then
    build_target loongarch64-efi \
        --prefix="$VT_GRUB_DIR/INSTALL/" \
        --target=loongarch64 --with-platform=efi \
        --host=x86_64-linux-gnu \
        HOST_CC=x86_64-linux-gnu-gcc \
        BUILD_CC=gcc \
        TARGET_CC=loongarch64-linux-gnu-gcc \
        TARGET_OBJCOPY=loongarch64-linux-gnu-objcopy \
        TARGET_STRIP=loongarch64-linux-gnu-strip \
        TARGET_NM=loongarch64-linux-gnu-nm \
        TARGET_RANLIB=loongarch64-linux-gnu-ranlib
    sh -e install.sh loongarch64
fi

MIPS64EL_CC=""
if command -v mips64el-linux-gnuabi64-gcc >/dev/null 2>&1; then
    MIPS64EL_CC=mips64el-linux-gnuabi64-gcc
elif command -v mips64el-linux-gnuabi64-gcc-12 >/dev/null 2>&1; then
    MIPS64EL_CC=mips64el-linux-gnuabi64-gcc-12
fi

if [ -n "$MIPS64EL_CC" ]; then
    build_target mips64el-efi \
        --prefix="$VT_GRUB_DIR/INSTALL/" \
        --target=mips64el --with-platform=efi \
        --host=x86_64-linux-gnu \
        --disable-werror \
        HOST_CC=x86_64-linux-gnu-gcc \
        BUILD_CC=gcc \
        TARGET_CC="$MIPS64EL_CC" \
        TARGET_OBJCOPY=mips64el-linux-gnuabi64-objcopy \
        TARGET_STRIP=mips64el-linux-gnuabi64-strip \
        TARGET_NM=mips64el-linux-gnuabi64-nm \
        TARGET_RANLIB=mips64el-linux-gnuabi64-ranlib
    sh -e install.sh mips64el
fi

python3 "$VT_GRUB_DIR/../scripts/check-runtime.py" --record-grub
