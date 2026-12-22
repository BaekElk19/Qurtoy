#!/usr/bin/env bash

set -euo pipefail

MANIFEST_WORK_DIR=
MANIFEST_MNT=

manifest_cleanup() {
    set +e
    if [ -n "${MANIFEST_MNT:-}" ]; then
        mountpoint -q "$MANIFEST_MNT" && umount "$MANIFEST_MNT"
    fi
    if [ -n "${MANIFEST_WORK_DIR:-}" ]; then
        rm -rf "$MANIFEST_WORK_DIR"
    fi
}

usage() {
    echo "Usage: $0 generate|verify [install_dir] [build_dir]" >&2
}

sha256_of() {
    sha256sum "$1" | awk '{print $1}'
}

mount_vtoyefi_image() {
    local install_dir=$1
    local work_dir=$2
    local raw_img="$work_dir/ventoy.disk.img"
    local mnt="$work_dir/mnt"

    mkdir -p "$mnt"
    xz -dc "$install_dir/ventoy/ventoy.disk.img.xz" > "$raw_img"
    mount -o loop,ro "$raw_img" "$mnt"
    printf '%s\n' "$mnt"
}

required_files() {
    cat <<'EOF'
grub/arm64-efi/normal.mod
EFI/BOOT/BOOTAA64.EFI
ventoy/ventoy_arm64.cpio
grub/loongarch64-efi/normal.mod
EFI/BOOT/BOOTLOONGARCH64.EFI
ventoy/ventoy_loongarch64.cpio
ventoy/ventoy_loongarch64.efi
ventoy/vtoyutil_loongarch64.efi
ventoy/iso9660_loongarch64.efi
ventoy/udf_loongarch64.efi
grub/mips64el-efi/normal.mod
EFI/BOOT/BOOTMIPS.EFI
ventoy/ventoy_mips64.cpio
EOF
}

generate_manifest() {
    local install_dir=${1:-.}
    local manifest="$install_dir/.qurtoy-materials-manifest"
    local mnt
    local source_iso=${QURTOY_LOONGARCH64_ISO:-/media/qur/Ventoy/loongarch64.iso}

    install_dir=$(cd "$install_dir" && pwd)
    if ! [ -f "$source_iso" ]; then
        echo "WARNING: missing LoongArch64 source ISO for manifest: $source_iso" >&2
        echo "WARNING: manifest will record source_loongarch64_iso_sha256 MISSING." >&2
    fi

    MANIFEST_WORK_DIR=$(mktemp -d /tmp/qurtoy-manifest.XXXXXX)
    trap manifest_cleanup EXIT
    mnt=$(mount_vtoyefi_image "$install_dir" "$MANIFEST_WORK_DIR")
    MANIFEST_MNT="$mnt"

    {
        echo "QURTOY_MATERIALS_MANIFEST_V1"
        echo "generated_at_utc $(date -u +%Y-%m-%dT%H:%M:%SZ)"
        echo "source_loongarch64_iso_name ${source_iso##*/}"
        if [ -f "$source_iso" ]; then
            echo "source_loongarch64_iso_sha256 $(sha256_of "$source_iso")"
        else
            echo "source_loongarch64_iso_sha256 MISSING"
        fi

        for path in \
            boot/boot.img \
            boot/core.img.xz \
            ventoy/ventoy.disk.img.xz \
            ventoy/version
        do
            echo "sha256 $path $(sha256_of "$install_dir/$path")"
        done

        for path in ventoy/ventoy.cpio ventoy/ventoy_arm64.cpio ventoy/ventoy_loongarch64.cpio ventoy/ventoy_mips64.cpio; do
            if [ -f "$install_dir/$path" ]; then
                echo "source_sha256 $path $(sha256_of "$install_dir/$path")"
            fi
        done

        for path in ventoy/ventoy.cpio ventoy/ventoy_loongarch64.cpio ventoy/ventoy_mips64.cpio; do
            echo "embedded_sha256 $path $(sha256_of "$mnt/$path")"
        done

        required_files | while read -r path; do
            test -f "$mnt/$path"
            echo "required $path present"
        done

        printf 'mips_path_count '
        find "$mnt" \( -iname '*mips*' -o -path '*/mips64el-efi*' \) -print | wc -l
    } > "$manifest"

    echo "Generated manifest: $manifest"
}

manifest_value() {
    local manifest=$1
    local key=$2
    awk -v key="$key" '$1 == key { $1=""; sub(/^ /, ""); print; exit }' "$manifest"
}

verify_manifest() {
    local install_dir=${1:-.}
    local manifest
    local mnt
    local path
    local expected
    local actual
    local count

    install_dir=$(cd "$install_dir" && pwd)
    manifest="$install_dir/.qurtoy-materials-manifest"

    if ! [ -f "$manifest" ]; then
        echo "ERROR: missing Qurtoy materials manifest: $manifest" >&2
        exit 1
    fi

    if ! head -n 1 "$manifest" | grep -qx 'QURTOY_MATERIALS_MANIFEST_V1'; then
        echo "ERROR: invalid Qurtoy materials manifest header: $manifest" >&2
        exit 1
    fi

    local source_iso_path
    local source_iso_hash
    source_iso_path=${QURTOY_LOONGARCH64_ISO:-$(manifest_value "$manifest" source_loongarch64_iso_path)}
    if [ -n "${QURTOY_LOONGARCH64_ISO:-}" ] && [ ! -f "$source_iso_path" ]; then
        echo "ERROR: source ISO does not exist: $source_iso_path" >&2
        exit 1
    fi
    source_iso_hash=$(manifest_value "$manifest" source_loongarch64_iso_sha256)
    if [ -z "$source_iso_hash" ] || [ "$source_iso_hash" = "MISSING" ]; then
        echo "ERROR: manifest does not contain a verified LoongArch64 source ISO hash." >&2
        echo "Regenerate materials with QURTOY_LOONGARCH64_ISO pointing to the original ISO." >&2
        exit 1
    fi
    if [ -f "$source_iso_path" ]; then
        actual=$(sha256_of "$source_iso_path")
        if [ "$actual" != "$source_iso_hash" ]; then
            echo "ERROR: LoongArch64 source ISO hash mismatch." >&2
            echo "expected $source_iso_hash" >&2
            echo "actual   $actual" >&2
            exit 1
        fi
    fi

    while read -r _ path expected; do
        [ -n "${path:-}" ] || continue
        if ! [ -f "$install_dir/$path" ]; then
            echo "ERROR: manifest file missing: $path" >&2
            exit 1
        fi
        actual=$(sha256_of "$install_dir/$path")
        if [ "$actual" != "$expected" ]; then
            echo "ERROR: manifest hash mismatch for $path" >&2
            echo "expected $expected" >&2
            echo "actual   $actual" >&2
            exit 1
        fi
    done < <(awk '$1 == "sha256" { print }' "$manifest")

    MANIFEST_WORK_DIR=$(mktemp -d /tmp/qurtoy-manifest-verify.XXXXXX)
    trap manifest_cleanup EXIT
    mnt=$(mount_vtoyefi_image "$install_dir" "$MANIFEST_WORK_DIR")
    MANIFEST_MNT="$mnt"

    while read -r _ path expected; do
        [ -n "${path:-}" ] || continue
        if ! [ -f "$mnt/$path" ]; then
            echo "ERROR: embedded manifest file missing: $path" >&2
            exit 1
        fi
        actual=$(sha256_of "$mnt/$path")
        if [ "$actual" != "$expected" ]; then
            echo "ERROR: embedded manifest hash mismatch for $path" >&2
            echo "expected $expected" >&2
            echo "actual   $actual" >&2
            exit 1
        fi
    done < <(awk '$1 == "embedded_sha256" { print }' "$manifest")

    while read -r _ path status; do
        [ "$status" = "present" ] || {
            echo "ERROR: invalid required-file manifest status for $path: $status" >&2
            exit 1
        }
        if ! [ -f "$mnt/$path" ]; then
            echo "ERROR: required embedded file missing: $path" >&2
            exit 1
        fi
    done < <(awk '$1 == "required" { print }' "$manifest")

    expected=$(manifest_value "$manifest" mips_path_count)
    count=$(find "$mnt" \( -iname '*mips*' -o -path '*/mips64el-efi*' \) -print | wc -l)
    if [ "$count" != "$expected" ] || [ "$count" -eq 0 ]; then
        echo "ERROR: embedded MIPS path count mismatch: expected $expected actual $count" >&2
        exit 1
    fi

    echo "Qurtoy materials manifest verified: $manifest"
}

cmd=${1:-}
case "$cmd" in
    generate)
        shift
        generate_manifest "$@"
        ;;
    verify)
        shift
        verify_manifest "$@"
        ;;
    *)
        usage
        exit 1
        ;;
esac
