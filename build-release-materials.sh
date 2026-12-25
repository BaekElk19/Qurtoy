#!/bin/bash

set -euo pipefail

ROOT_DIR=$(cd -- "$(dirname -- "$0")" && pwd)
WINDOWS_PACKAGE_DIR="$ROOT_DIR/Ventoy2Disk/windows_make_disk_package"

assert_new_authorization_image() {
    local image=$1

    if ! xz -dc "$image" | grep -aF 'qurtoy.maint.auth' >/dev/null; then
        echo "ERROR: $image does not contain qurtoy.maint.auth." >&2
        echo "ERROR: Windows package would miss the maintenance authorization fallback." >&2
        exit 1
    fi
}

sync_windows_package_materials() {
    if ! [ -d "$WINDOWS_PACKAGE_DIR" ]; then
        echo "ERROR: Windows package directory not found: $WINDOWS_PACKAGE_DIR" >&2
        return 1
    fi

    mkdir -p "$WINDOWS_PACKAGE_DIR/boot" "$WINDOWS_PACKAGE_DIR/ventoy"
    cp -a "$ROOT_DIR/INSTALL/boot/boot.img" "$WINDOWS_PACKAGE_DIR/boot/"
    cp -a "$ROOT_DIR/INSTALL/boot/core.img.xz" "$WINDOWS_PACKAGE_DIR/boot/"
    cp -a "$ROOT_DIR/INSTALL/ventoy/ventoy.disk.img.xz" "$WINDOWS_PACKAGE_DIR/ventoy/"
    cp -a "$ROOT_DIR/INSTALL/ventoy/version" "$WINDOWS_PACKAGE_DIR/ventoy/"

    rm -f "$WINDOWS_PACKAGE_DIR/ventoy/ventoy_4k.disk.img.xz"
    bash "$ROOT_DIR/INSTALL/qurtoy_kunlun_payload.sh" "$WINDOWS_PACKAGE_DIR"
    assert_new_authorization_image "$WINDOWS_PACKAGE_DIR/ventoy/ventoy.disk.img.xz"
}

build_user=()
if [[ $EUID == 0 && -n ${SUDO_USER:-} && $SUDO_USER != root ]]; then
    build_user=(sudo -u "$SUDO_USER" env
        QURTOY_EDK_CACHE="${QURTOY_EDK_CACHE:-}"
        QURTOY_QEMU_DIR="${QURTOY_QEMU_DIR:-}"
        QURTOY_DEBIAN_DIR="${QURTOY_DEBIAN_DIR:-}"
        QURTOY_WINDOWS_BUILD="${QURTOY_WINDOWS_BUILD:-}")
fi
cd "$ROOT_DIR/GRUB2"
"${build_user[@]}" bash ./buildgrub.sh

cd "$ROOT_DIR/EfiISO"
"${build_user[@]}" sh ./mkefiiso.sh

cd "$ROOT_DIR/INSTALL"
bash ./qurtoy_materials.sh
bash ./tool/qurtoy_materials_manifest.sh verify "$ROOT_DIR/INSTALL"

echo "Qurtoy release materials refreshed under $ROOT_DIR/INSTALL/qurtoy_materials_build and published to $ROOT_DIR/INSTALL"

sync_windows_package_materials
cmp "$WINDOWS_PACKAGE_DIR/ventoy/ventoy.disk.img.xz" "$ROOT_DIR/INSTALL/ventoy/ventoy.disk.img.xz"
"${build_user[@]}" python3 "$ROOT_DIR/scripts/check-runtime.py" "$WINDOWS_PACKAGE_DIR/ventoy/ventoy.disk.img.xz"
if [[ -n ${QURTOY_WINDOWS_BUILD:-} ]]; then
    "${build_user[@]}" python3 "$ROOT_DIR/scripts/package-windows.py" "$QURTOY_WINDOWS_BUILD"
fi
echo "Windows package materials refreshed under $WINDOWS_PACKAGE_DIR"
