#!/usr/bin/env bash
# Build in a fresh tree. Never overlay files onto an existing EDK workspace.
set -eo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -m "${1:?EFI output directory required}")
cache=${QURTOY_EDK_CACHE:-"$here/../build/edk-cache"}
mkdir -p "$cache" "$out"
cache=$(realpath "$cache")
work=$(mktemp -d "$cache/build.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
cd "$work"
unpack() {
    local repo=$1 commit=$2 digest=$3 dir=$4
    local file="$cache/$commit.tgz"
    if [ ! -f "$file" ]; then
        curl --fail --location --retry 3 "https://codeload.github.com/$repo/tar.gz/$commit" -o "$work/archive"
        echo "$digest  $work/archive" | sha256sum -c -
        mv "$work/archive" "$file"
    fi
    echo "$digest  $file" | sha256sum -c -
    mkdir -p "$dir"
    tar -xzf "$file" --strip-components=1 -C "$dir"
}
unpack tianocore/edk2 2970e5699ba6267f3384ffab20f96647578aebc8 d4956bf7c7dc65aec6c81e0e2346f8c49d196ba1ba1df62b79375467774c85ce .
unpack google/brotli e230f474b87134e8c6c85b630084c612057f253e a9ba3940267de5dd73581a47c2e81b3eb1e1df6a704138c599020d66f3677a92 BaseTools/Source/C/BrotliCompress/brotli
cp -a BaseTools/Source/C/BrotliCompress/brotli/. MdeModulePkg/Library/BrotliCustomDecompressLib/brotli/
unpack MIPI-Alliance/public-mipi-sys-t 370b5944c046bab043dd8b133727b2135af7747a 9fda3b9a78343ab2be6f06ce6396536e7e065abac29b47c8eb2e42cbb4c4f00b MdePkg/Library/MipiSysTLib/mipisyst
unpack devicetree-org/pylibfdt cfff805481bdea27f900c32698171286542b8d3c 1193910f475fde07f3cd4fe1c1a353d69b8cedb574967134838fcdc8208d224e MdePkg/Library/BaseFdtLib/libfdt
apps="$here/edk2_mod/edk2-edk2-stable201911/MdeModulePkg/Application"
cp -a "$apps/Ventoy" "$apps/VtoyUtil" MdeModulePkg/Application/
cat >>MdeModulePkg/MdeModulePkg.dsc <<'EOF'

[Components]
  MdeModulePkg/Application/Ventoy/Ventoy.inf
  MdeModulePkg/Application/VtoyUtil/VtoyUtil.inf
EOF
export WORKSPACE="$work" PACKAGES_PATH="$work" EDK_TOOLS_PATH="$work/BaseTools"
export GCC_AARCH64_PREFIX=aarch64-linux-gnu- GCC_LOONGARCH64_PREFIX=loongarch64-linux-gnu-
make -C BaseTools -j"${JOBS:-4}"
set --
. ./edksetup.sh
for pair in AARCH64:aa64 X64:x64 IA32:ia32 LOONGARCH64:loongarch64; do
    arch=${pair%:*}
    for app in Ventoy VtoyUtil; do
        build -p MdeModulePkg/MdeModulePkg.dsc -a "$arch" -b RELEASE -t GCC \
            -m "MdeModulePkg/Application/$app/$app.inf"
        install -m 0644 "Build/MdeModule/RELEASE_GCC/$arch/$app.efi" "$out/${app,,}_${pair#*:}.efi"
    done
done
# The legacy AArch64 ISO9660 driver faults when installing its filesystem.
# Build the same pinned EfiFs port used by LoongArch, in this disposable tree.
unpack pbatard/EfiFs 0f1b63b92f61f23fe17697d24df7164f1d13fa1f 489830cc83a8501ffd70daf675c1e2788df36cf175acde2e6ec73b13942768b0 EfiFsPkg
unpack rhboot/grub2 f10ad08fa2a02dce95774c1b5caee38254b30531 2d9524defd070151586eec0372baf414731b004513a127535394bbf2e2031fa2 EfiFsPkg/grub
patch --batch -p1 -d EfiFsPkg < "$here/efifs-ventoy.patch"
patch --batch -p1 -d EfiFsPkg/grub < EfiFsPkg/0001-GRUB-fixes.patch
bash EfiFsPkg/set_grub_cpu.sh AARCH64
build -p EfiFsPkg/EfiFsPkg.dsc -a AARCH64 -b RELEASE -t GCC \
    -m EfiFsPkg/EfiFsPkg/Iso9660.inf
install -m 0644 Build/EfiFs/RELEASE_GCC/AARCH64/iso9660.efi "$out/iso9660_aa64.efi"
file "$out"/*.efi
