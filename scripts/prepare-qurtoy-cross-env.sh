#!/usr/bin/env bash
set -euo pipefail

mode=${1:---check}

case "$mode" in
    --check|--install|--print-apt)
        ;;
    *)
        echo "Usage: $0 [--check|--install|--print-apt]" >&2
        exit 2
        ;;
esac

apt_packages=(
    build-essential
    autoconf
    automake
    autopoint
    gettext
    bison
    flex
    gawk
    pkg-config
    xz-utils
    mtools
    xorriso
    gcc-aarch64-linux-gnu
    binutils-aarch64-linux-gnu
    gcc-loongarch64-linux-gnu
    binutils-loongarch64-linux-gnu
    qemu-system-arm
    qemu-system-misc
    qemu-efi-aarch64
    qemu-efi-loongarch64
)

required_commands=(
    gcc
    make
    autoconf
    automake
    autopoint
    gettext
    bison
    flex
    gawk
    pkg-config
    xz
    mcopy
    xorriso
    aarch64-linux-gnu-gcc
    aarch64-linux-gnu-objcopy
    aarch64-linux-gnu-strip
    aarch64-linux-gnu-nm
    aarch64-linux-gnu-ranlib
    loongarch64-linux-gnu-gcc
    loongarch64-linux-gnu-objcopy
    loongarch64-linux-gnu-strip
    loongarch64-linux-gnu-nm
    loongarch64-linux-gnu-ranlib
    qemu-system-aarch64
    qemu-system-loongarch64
)

required_paths=(
    /usr/share/qemu-efi-aarch64/QEMU_EFI.fd
    /usr/share/qemu-efi-loongarch64/QEMU_EFI.fd
)

if [ "$mode" = "--print-apt" ]; then
    printf '%s\n' "${apt_packages[@]}"
    exit 0
fi

if [ "$mode" = "--install" ]; then
    if ! command -v apt-get >/dev/null 2>&1; then
        echo "apt-get is not available; install these packages manually:" >&2
        printf '  %s\n' "${apt_packages[@]}" >&2
        exit 1
    fi

    sudo apt-get install -y "${apt_packages[@]}"
fi

missing=0

echo "Checking required commands..."
for cmd in "${required_commands[@]}"; do
    if command -v "$cmd" >/dev/null 2>&1; then
        printf 'FOUND   %-34s %s\n' "$cmd" "$(command -v "$cmd")"
    else
        printf 'MISSING %-34s\n' "$cmd"
        missing=1
    fi
done

echo "Checking required firmware..."
for path in "${required_paths[@]}"; do
    if [ -r "$path" ]; then
        printf 'FOUND   %s\n' "$path"
    else
        printf 'MISSING %s\n' "$path"
        missing=1
    fi
done

if [ "$missing" -ne 0 ]; then
    echo
    echo "Install command:"
    printf 'sudo apt-get install -y'
    printf ' %q' "${apt_packages[@]}"
    echo
    exit 1
fi

echo "Qurtoy ARM64 and LoongArch64 cross environment is ready."
