#!/usr/bin/env bash
# Qurtoy LoongArch compatibility payload, maintained by Qur.
set -euo pipefail

install_dir=$(cd -- "$(dirname -- "$0")" && pwd)
destination=${1:?Usage: qurtoy_kunlun_payload.sh PACKAGE_DIR}
destination="$destination/loongarch64-kunlun"
mkdir -p "$destination/EFI/BOOT"
install -m 0644 "$install_dir/EFI/BOOT/BOOTLOONGARCH64.EFI" "$destination/EFI/BOOT/"
touch "$destination/EFI/BOOT/.ventoyignore"
install -m 0644 "$install_dir/loongarch64-kunlun/"{README.txt,startup.nsh} "$destination/"
