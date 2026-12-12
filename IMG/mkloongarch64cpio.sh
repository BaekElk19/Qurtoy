#!/usr/bin/env bash

set -euo pipefail

BASE_DIR=$(cd -- "$(dirname -- "$0")" && pwd)
QURTOY_DIR=$(cd "$BASE_DIR/.." && pwd)
REPO_ROOT=$(cd "$QURTOY_DIR/.." && pwd)

iso_path=${1:-${QURTOY_LOONGARCH64_ISO:-/media/qur/Ventoy/loongarch64.iso}}
common_cpio=${QURTOY_COMMON_CPIO:-$BASE_DIR/ventoy.cpio}
arm64_cpio=${QURTOY_ARM64_CPIO:-$BASE_DIR/ventoy_arm64.cpio}
vtoytool_src=${QURTOY_VTOYTOOL_SRC:-$QURTOY_DIR/VtoyTool}
vtchmod_src=${QURTOY_VTCHMOD_SRC:-$QURTOY_DIR/BUSYBOX/chmod/vtchmod.c}
work=${QURTOY_LOONGARCH64_RUNTIME_WORK:-$QURTOY_DIR/build/loongarch64-runtime}

if ! [ -f "$iso_path" ]; then
    echo "missing LoongArch64 ISO: $iso_path" >&2
    echo "Set QURTOY_LOONGARCH64_ISO to the UOS LoongArch64 ISO used for runtime extraction." >&2
    exit 1
fi

if ! [ -f "$common_cpio" ]; then
    echo "missing common cpio source: $common_cpio" >&2
    exit 1
fi

if ! [ -f "$arm64_cpio" ]; then
    echo "missing ARM64 cpio source: $arm64_cpio" >&2
    exit 1
fi

if ! [ -d "$vtoytool_src/BabyISO" ] || ! [ -f "$vtoytool_src/vtoytool.c" ]; then
    echo "missing Qurtoy VtoyTool source directory: $vtoytool_src" >&2
    exit 1
fi

if ! [ -f "$vtchmod_src" ]; then
    echo "missing Qurtoy vtchmod source: $vtchmod_src" >&2
    exit 1
fi

for cmd in 7z cpio xz loongarch64-linux-gnu-gcc loongarch64-linux-gnu-strip; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "missing required command: $cmd" >&2
        exit 1
    fi
done

rm -rf "$work"
mkdir -p "$work"/{bin,common,iso,initrd,loongarch64,tool}

echo "Extracting LoongArch64 initrd from $iso_path"
7z x -y -o"$work/iso" "$iso_path" boot/initrd.img >/dev/null

(
    cd "$work/initrd"
    if xz -dc "$work/iso/boot/initrd.img" 2>/dev/null; then
        :
    elif lz4 -dc "$work/iso/boot/initrd.img" 2>/dev/null; then
        :
    elif zcat "$work/iso/boot/initrd.img" 2>/dev/null; then
        :
    else
        cat "$work/iso/boot/initrd.img"
    fi | cpio -id --quiet
)

for path in usr/bin/busybox usr/bin/xzcat usr/sbin/dmsetup; do
    if ! [ -f "$work/initrd/$path" ]; then
        echo "required runtime file missing in ISO initrd: $path" >&2
        exit 1
    fi
done

echo "Building LoongArch64 Ventoy helper binaries"
loongarch64-linux-gnu-gcc -Os -static \
    -DVTOY_LOONGARCH64 -D_FILE_OFFSET_BITS=64 -DBUILD_VTOY_TOOL \
    "$vtoytool_src"/*.c \
    "$vtoytool_src"/BabyISO/*.c \
    -I"$vtoytool_src"/BabyISO \
    -Wall -o "$work/bin/vtoytool_l64"
loongarch64-linux-gnu-strip --strip-all "$work/bin/vtoytool_l64"

loongarch64-linux-gnu-gcc -Os -static \
    "$vtchmod_src" \
    -o "$work/bin/vtchmodl64"
loongarch64-linux-gnu-strip --strip-all "$work/bin/vtchmodl64"

cat > "$work/bin/xzminidecl64.c" <<'EOF'
#include <unistd.h>

int main(void)
{
    char *const argv[] = { "/ventoy/busybox/l64", "xzcat", 0 };
    char *const envp[] = { 0 };
    execve(argv[0], argv, envp);
    return 127;
}
EOF

loongarch64-linux-gnu-gcc -Os -static "$work/bin/xzminidecl64.c" -o "$work/bin/xzminidecl64"
loongarch64-linux-gnu-strip --strip-all "$work/bin/xzminidecl64"

echo "Rebuilding common ventoy.cpio with LoongArch64 prebusybox dispatch"
(
    cd "$work/common"
    cpio -id --quiet < "$common_cpio"

    if ! grep -q 'busyboxl64\.xz' sbin/init; then
        perl -0pi -e 's#if \[ -e \$BUSYBOX_PATH/busyboxaa64\.xz \]; then#if [ -e \$BUSYBOX_PATH/busyboxl64.xz ]; then\n    export VTOY_ARCH=loongarch64\nelif [ -e \$BUSYBOX_PATH/busyboxaa64.xz ]; then#' sbin/init
    fi
    if ! grep -q 'busybox is pre-unpacked in ventoy_loongarch64\.cpio' sbin/init; then
        perl -0pi -e 's@if \[ "\$VTOY_ARCH" = "aarch64" \]; then@if [ "\$VTOY_ARCH" = "loongarch64" ]; then\n    # busybox is pre-unpacked in ventoy_loongarch64.cpio for old 4.19 kernels.\n    true\nelif [ "\$VTOY_ARCH" = "aarch64" ]; then@' sbin/init
    fi
    if ! grep -q 'Use LoongArch64 busybox toolkit' sbin/init; then
        perl -0pi -e 's#if \[ "\$VTOY_ARCH" = "x86_64" \]; then\n    echo "Use x86_64 busybox toolkit#if [ "\$VTOY_ARCH" = "loongarch64" ]; then\n    echo "Use LoongArch64 busybox toolkit ..." >>\$VTLOG\n    ln -s \$BUSYBOX_PATH/xzminidecl64 \$BUSYBOX_PATH/xzminidec\n    ln -s \$VTOY_PATH/tool/dmsetupla64 \$VTOY_PATH/tool/dmsetup\nelif [ "\$VTOY_ARCH" = "x86_64" ]; then\n    echo "Use x86_64 busybox toolkit#' sbin/init
    fi

    grep -q 'busybox is pre-unpacked in ventoy_loongarch64.cpio' sbin/init
    find . | cpio -o -H newc --owner=root:root > "$BASE_DIR/ventoy.cpio"
)

echo "Building ventoy_loongarch64.cpio"
mkdir -p "$work/loongarch64"/ventoy/{busybox,tool/vtoytool/00}

cp -a "$work/initrd/usr/bin/busybox" "$work/loongarch64/ventoy/busybox/l64"
cp -a "$work/initrd/usr/bin/busybox" "$work/loongarch64/ventoy/busybox/busybox"
xz -c -9 --check=crc64 "$work/initrd/usr/bin/busybox" > "$work/loongarch64/ventoy/busybox/busyboxl64.xz"
cp -a "$work/bin/xzminidecl64" "$work/loongarch64/ventoy/busybox/xzminidecl64"
cp -a "$work/bin/vtchmodl64" "$work/loongarch64/ventoy/busybox/vtchmodl64"

mkdir -p "$work/loongarch64/etc/ld.so.conf.d" \
         "$work/loongarch64/usr/lib64" \
         "$work/loongarch64/usr/lib/loongarch64-linux-gnu"

cp -aP "$work/initrd/lib" "$work/loongarch64/"
cp -aP "$work/initrd/lib64" "$work/loongarch64/"
cp -aP "$work/initrd/etc/ld.so.cache" "$work/loongarch64/etc/"
cp -aP "$work/initrd/etc/ld.so.conf" "$work/loongarch64/etc/"
cp -aP "$work/initrd/etc/ld.so.conf.d/"*.conf "$work/loongarch64/etc/ld.so.conf.d/"
cp -aP "$work/initrd/usr/lib64/ld.so.1" "$work/loongarch64/usr/lib64/"

for lib in \
    ld-2.28.so ld.so.1 \
    libc-2.28.so libc.so.6 \
    libresolv-2.28.so libresolv.so.2 \
    libdevmapper.so.1.02.1
do
    cp -aP "$work/initrd/usr/lib/loongarch64-linux-gnu/$lib" \
        "$work/loongarch64/usr/lib/loongarch64-linux-gnu/"
done

(
    cd "$work/tool"
    cpio -id --quiet < "$arm64_cpio"
    mkdir -p unpack
    cd unpack
    xz -dc ../ventoy/tool.cpio.xz | cpio -id --quiet

    perl -0pi -e 's#if \$GREP -q aarch64 \$VTOY_PATH/ventoy_arch; then#if \$GREP -q loongarch64 \$VTOY_PATH/ventoy_arch; then\n    for vtdir in \$(ls \$VTOY_PATH/tool/vtoytool/); do\n        echo "try \$VTOY_PATH/tool/vtoytool/\$vtdir/ ..." >> \$VTLOG\n        if \$VTOY_PATH/tool/vtoytool/\$vtdir/vtoytool_l64 --install 2>>\$VTLOG; then\n            echo "vtoytool_l64 OK" >> \$VTLOG\n            break\n        fi\n    done\nelif \$GREP -q aarch64 \$VTOY_PATH/ventoy_arch; then#' tool/vtoytool_install.sh

    rm -f tool/dmsetupaa64 tool/vtoy_fuse_iso_aa64 tool/unsquashfs_aa64
    rm -f tool/vtoytool/00/vtoytool_aa64 tool/vtoytool/00/vtoytool_m64e
    cp -a "$work/initrd/usr/sbin/dmsetup" tool/dmsetupla64
    cp -a "$work/bin/vtoytool_l64" tool/vtoytool/00/
    find tool | cpio -o -H newc --owner=root:root > ../tool.cpio
    xz -9 --check=crc64 ../tool.cpio
)

cp -a "$work/tool/tool.cpio.xz" "$work/loongarch64/ventoy/tool.cpio.xz"

(
    cd "$work/loongarch64"
    chmod -R u+rwX,go+rX .
    test -x ventoy/busybox/busybox
    test -f ventoy/tool.cpio.xz
    find . | cpio -o -H newc --owner=root:root > "$BASE_DIR/ventoy_loongarch64.cpio"
)

echo "Generated:"
ls -lh "$BASE_DIR/ventoy.cpio" "$BASE_DIR/ventoy_loongarch64.cpio"
sha256sum "$BASE_DIR/ventoy.cpio" "$BASE_DIR/ventoy_loongarch64.cpio"
file "$work/bin/vtoytool_l64" "$work/bin/vtchmodl64"

install_ventoy_dir="$QURTOY_DIR/INSTALL/ventoy"
if [ -d "$install_ventoy_dir" ]; then
    cp -a "$BASE_DIR/ventoy.cpio" "$install_ventoy_dir/"
    cp -a "$BASE_DIR/ventoy_loongarch64.cpio" "$install_ventoy_dir/"
    echo "Synced:"
    ls -lh "$install_ventoy_dir/ventoy.cpio" "$install_ventoy_dir/ventoy_loongarch64.cpio"
    sha256sum "$install_ventoy_dir/ventoy.cpio" "$install_ventoy_dir/ventoy_loongarch64.cpio"
fi
