#!/usr/bin/env bash
set -eo pipefail

# Use dedicated, writable EDK2 and EfiFs checkouts prepared from the documented pins.
edk=$(realpath "${1:?Usage: build-loongarch64.sh EDK2_DIR EFIFS_DIR OUTPUT_DIR}")
efifs=$(realpath "${2:?EfiFs checkout required}")
out=$(realpath -m "${3:?Output directory required}")
here=$(cd -- "$(dirname -- "$0")" && pwd)
apps="$here/edk2_mod/edk2-edk2-stable201911/MdeModulePkg/Application"

for app in Ventoy VtoyUtil; do
    mkdir -p "$edk/MdeModulePkg/Application/$app"
    cp -a "$apps/$app/." "$edk/MdeModulePkg/Application/$app/"
done
dsc="$edk/MdeModulePkg/MdeModulePkg.dsc"
if ! grep -q 'Application/Ventoy/Ventoy.inf' "$dsc"; then
    cat >> "$dsc" <<'EOF'

[Components.LOONGARCH64]
  MdeModulePkg/Application/Ventoy/Ventoy.inf
  MdeModulePkg/Application/VtoyUtil/VtoyUtil.inf
EOF
fi

if ! grep -q g_fs_name_nocase "$efifs/src/logging.c"; then
    patch --batch -p1 -d "$efifs" < "$here/efifs-ventoy.patch"
fi
if ! grep -q '^#ifndef ARRAY_SIZE' "$efifs/grub/include/grub/misc.h"; then
    patch --batch -p1 -d "$efifs/grub" < "$efifs/0001-GRUB-fixes.patch"
fi

bash "$efifs/set_grub_cpu.sh" LOONGARCH64
ln -sfn "$efifs" "$edk/EfiFsPkg"
mkdir -p "$out"
cd "$edk"
export WORKSPACE="$edk"
export PACKAGES_PATH="$edk"
export EDK_TOOLS_PATH="$edk/BaseTools"
export GCC_LOONGARCH64_PREFIX="${GCC_LOONGARCH64_PREFIX:-loongarch64-linux-gnu-}"

make -C BaseTools -j"${JOBS:-4}"
setup_edk() {
    set --
    . ./edksetup.sh
}
setup_edk

for app in Ventoy VtoyUtil; do
    build -p MdeModulePkg/MdeModulePkg.dsc -a LOONGARCH64 -b RELEASE -t GCC \
        -m "MdeModulePkg/Application/$app/$app.inf"
    install -m 0644 "Build/MdeModule/RELEASE_GCC/LOONGARCH64/$app.efi" \
        "$out/${app,,}_loongarch64.efi"
done
for driver in Iso9660 Udf; do
    build -p EfiFsPkg/EfiFsPkg.dsc -a LOONGARCH64 -b RELEASE -t GCC \
        -m "EfiFsPkg/EfiFsPkg/$driver.inf"
    install -m 0644 "Build/EfiFs/RELEASE_GCC/LOONGARCH64/${driver,,}.efi" \
        "$out/${driver,,}_loongarch64.efi"
done

file "$out/"{ventoy,vtoyutil,iso9660,udf}_loongarch64.efi
