#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ $EUID == 0 && -n ${SUDO_USER:-} && $SUDO_USER != root ]]; then
    exec sudo -u "$SUDO_USER" env QURTOY_DEBIAN_DIR="${QURTOY_DEBIAN_DIR:-}" \
        QURTOY_EDK_CACHE="${QURTOY_EDK_CACHE:-}" QURTOY_QEMU_DIR="${QURTOY_QEMU_DIR:-}" \
        bash scripts/build-runtime.sh
fi
export QURTOY_DEBIAN_DIR=${QURTOY_DEBIAN_DIR:-$PWD/build/debian-loong64}
python3 scripts/loong64-debian.py "$QURTOY_DEBIAN_DIR"
mkdir -p build
stage=$(mktemp -d "$PWD/build/runtime.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
python3 scripts/check-runtime.py --inputs > "$stage/inputs"
gcc -Wall -Werror -I EDK2/edk2_mod/edk2-edk2-stable201911/MdeModulePkg/Application/Ventoy \
    scripts/test-efi-layout.c -o "$stage/layout"
"$stage/layout"
python3 scripts/test-mips-relocator.py
python3 scripts/test-efi-drivers.py
bash EDK2/build-apps.sh "$stage/efi"
bash IMG/mkcpio.sh "$stage"
(cd IMG && bash -e -o pipefail mkloopex.sh)
install -m 0644 "$stage"/efi/*.efi INSTALL/ventoy/
python3 scripts/check-runtime.py --record "$stage"
