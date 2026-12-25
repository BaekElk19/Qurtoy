#!/usr/bin/env bash
# Without an architecture, keep the existing Windows package layout.
set -euo pipefail
install_dir=$(cd -- "$(dirname -- "$0")" && pwd)
destination=${1:?Usage: qurtoy_kunlun_payload.sh PACKAGE_DIR [arm64|loongarch64|mips64el|x86_64|i386]}
if (( $# == 1 )); then
    destination="$destination/loongarch64-kunlun"
    mkdir -p "$destination/EFI/BOOT"
    install -m 0644 "$install_dir/EFI/BOOT/BOOTLOONGARCH64.EFI" "$destination/EFI/BOOT/"
    touch "$destination/EFI/BOOT/.ventoyignore"
    install -m 0644 "$install_dir/loongarch64-kunlun/"{README.txt,startup.nsh} "$destination/"
    exit 0
fi
(( $# == 2 )) || exit 2

# Explicit opt-in only. Preserve the complete installed x86 chain.
case "$2" in
    arm64) files=(BOOTAA64.EFI) ;;
    loongarch64) files=(BOOTLOONGARCH64.EFI BOOTLOONGARCH.EFI) ;;
    mips64el) files=(BOOTMIPS.EFI) ;;
    x86_64) files=(BOOTX64.EFI grub.efi grubx64_real.efi MokManager.efi) ;;
    i386) files=(BOOTIA32.EFI grubia32.efi grubia32_real.efi mmia32.efi) ;;
    *) echo "Unsupported EFI architecture: $2" >&2; exit 2 ;;
esac
for name in "${files[@]}"; do
    test -s "$install_dir/EFI/BOOT/$name" || { echo "Missing $name" >&2; exit 1; }
done
mkdir -p "$destination"
destination="$destination/kunlun-$2"
mkdir "$destination"
mkdir -p "$destination/EFI/BOOT"
for name in "${files[@]}"; do
    install -m 0644 "$install_dir/EFI/BOOT/$name" "$destination/EFI/BOOT/"
done
touch "$destination/EFI/BOOT/.ventoyignore"
# Limit Shell execution to the filesystem selected by the operator.
printf '%s\r\n' 'echo -off' "\\EFI\\BOOT\\${files[0]}" >"$destination/startup.nsh"
