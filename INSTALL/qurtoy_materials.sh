#!/bin/bash

set -euo pipefail

BASE_DIR=$(cd -- "$(dirname -- "$0")" && pwd)
GRUB_DIR="$BASE_DIR/../GRUB2/INSTALL"
OUT_DIR="$BASE_DIR/qurtoy_materials_build"
BOOT_OUT_DIR="$OUT_DIR/boot"
VENTOY_OUT_DIR="$OUT_DIR/ventoy"
IMG_BIN="$OUT_DIR/qurtoy-materials.img.bin"
TMPMNT="$OUT_DIR/qurtoy-materials.mnt"

cd "$BASE_DIR"

normalize_text_file() {
    if command -v dos2unix >/dev/null 2>&1; then
        dos2unix -q "$1"
    fi
}

normalize_text_file ./tool/ventoy_lib.sh
. ./tool/ventoy_lib.sh
. ./qurtoy_vtoyefi_payload.sh

refresh_runtime_payloads() {
    local img_dir="$BASE_DIR/../IMG"
    local source_iso=${QURTOY_LOONGARCH64_ISO:-/media/qur/Ventoy/loongarch64.iso}

    if ! [ -f "$source_iso" ]; then
        echo "WARNING: missing LoongArch64 source ISO: $source_iso" >&2
        echo "WARNING: reusing existing INSTALL/ventoy LoongArch64 runtime payload." >&2
        if [ "$(id -u)" -eq 0 ] && [ -n "${SUDO_USER:-}" ]; then
            sudo -n -u "$SUDO_USER" env QURTOY_SKIP_LOONGARCH64_REFRESH=1 \
                bash -c 'cd "$1" && bash ./mkcpio.sh && bash ./mkloopex.sh' _ "$img_dir"
        else
            (
                cd "$img_dir"
                QURTOY_SKIP_LOONGARCH64_REFRESH=1 bash ./mkcpio.sh
                bash ./mkloopex.sh
            )
        fi
        return
    fi

    if [ "$(id -u)" -eq 0 ] && [ -n "${SUDO_USER:-}" ]; then
        sudo -n -u "$SUDO_USER" env \
            QURTOY_LOONGARCH64_ISO="$source_iso" \
            bash -c 'cd "$1" && bash ./mkcpio.sh && bash ./mkloopex.sh' _ "$img_dir"
    else
        (
            cd "$img_dir"
            export QURTOY_LOONGARCH64_ISO="$source_iso"
            bash ./mkcpio.sh
            bash ./mkloopex.sh
        )
    fi
}

publish_install_materials() {
    mkdir -p "$BASE_DIR/boot" "$BASE_DIR/ventoy"

    cp -a "$BOOT_OUT_DIR/boot.img" "$BASE_DIR/boot/"
    cp -a "$BOOT_OUT_DIR/core.img.xz" "$BASE_DIR/boot/"
    cp -a "$VENTOY_OUT_DIR/ventoy.disk.img.xz" "$BASE_DIR/ventoy/"
    cp -a "$VENTOY_OUT_DIR/version" "$BASE_DIR/ventoy/"

    if [ "$(id -u)" -eq 0 ] && [ -n "${SUDO_USER:-}" ]; then
        local sudo_group
        sudo_group=$(id -gn "$SUDO_USER")
        chown -R "$SUDO_USER:$sudo_group" \
            "$OUT_DIR" \
            "$BASE_DIR/boot/boot.img" \
            "$BASE_DIR/boot/core.img.xz" \
            "$BASE_DIR/ventoy/ventoy.disk.img.xz" \
            "$BASE_DIR/ventoy/version"
    fi
}

if ! [ -d "$GRUB_DIR" ]; then
    echo "$GRUB_DIR not exist"
    echo "Run ../GRUB2/buildgrub.sh first."
    exit 1
fi

for required in ./grub/grub.cfg ./EFI/BOOT ./ventoy ./tool/i386/vtoycli ./tool/x86_64/vtoycli ./tool/aarch64/vtoycli; do
    if ! [ -e "$required" ]; then
        echo "required path missing: $required"
        exit 1
    fi
done

refresh_runtime_payloads

LOOP=$(losetup -f)

cleanup() {
    set +e
    mountpoint -q "$TMPMNT" && umount "$TMPMNT"
    [ -d "$TMPMNT" ] && rm -rf "$TMPMNT"
    losetup -a | grep -q "^$LOOP:" && losetup -d "$LOOP"
    [ -f "$IMG_BIN" ] && rm -f "$IMG_BIN"
}
trap cleanup EXIT

mkdir -p "$OUT_DIR"
rm -f "$IMG_BIN"
dd if=/dev/zero of="$IMG_BIN" bs=1M count=256 status=none
losetup -P "$LOOP" "$IMG_BIN"

while ! grep -q 524288 /sys/block/${LOOP#/dev/}/size 2>/dev/null; do
    echo "wait $LOOP ..."
    sleep 1
done

format_ventoy_disk_mbr 0 "$LOOP" fdisk
"$GRUB_DIR/sbin/grub-bios-setup" --skip-fs-probe --directory="./grub/i386-pc" "$LOOP"

curver=$(get_ventoy_version_from_cfg ./grub/grub.cfg)
mkdir -p "$TMPMNT"
mount "${LOOP}p2" "$TMPMNT"

qurtoy_populate_vtoyefi_payload "$TMPMNT"

umount "$TMPMNT"
rm -rf "$TMPMNT"

mkdir -p "$BOOT_OUT_DIR" "$VENTOY_OUT_DIR"
echo "$curver" > "$VENTOY_OUT_DIR/version"
dd if="$LOOP" of="$BOOT_OUT_DIR/boot.img" bs=1 count=512 status=none
rm -f "$BOOT_OUT_DIR/core.img" "$BOOT_OUT_DIR/core.img.xz"
dd if="$LOOP" of="$BOOT_OUT_DIR/core.img" bs=512 count=2047 skip=1 status=none
xz --check=crc32 -f "$BOOT_OUT_DIR/core.img"

rm -f "$VENTOY_OUT_DIR/ventoy.disk.img" "$VENTOY_OUT_DIR/ventoy.disk.img.xz"
dd status=none if="$LOOP" of="$VENTOY_OUT_DIR/ventoy.disk.img" bs=512 count=$VENTOY_SECTOR_NUM skip=$part2_start_sector
xz --check=crc32 -f "$VENTOY_OUT_DIR/ventoy.disk.img"

publish_install_materials

bash ./tool/qurtoy_materials_manifest.sh generate "$BASE_DIR" "$OUT_DIR"

echo "Generated:"
echo "  $BOOT_OUT_DIR/boot.img"
echo "  $BOOT_OUT_DIR/core.img.xz"
echo "  $VENTOY_OUT_DIR/ventoy.disk.img.xz"
echo "  $VENTOY_OUT_DIR/version"
echo "Published:"
echo "  $BASE_DIR/boot/boot.img"
echo "  $BASE_DIR/boot/core.img.xz"
echo "  $BASE_DIR/ventoy/ventoy.disk.img.xz"
echo "  $BASE_DIR/ventoy/version"
