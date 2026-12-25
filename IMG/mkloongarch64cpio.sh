#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
root=$(cd .. && pwd)
debs=${QURTOY_DEBIAN_DIR:-$root/build/debian-loong64}
vtoytool_src=${QURTOY_VTOYTOOL_SRC:-$root/VtoyTool}
vtchmod_src=${QURTOY_VTCHMOD_SRC:-$root/BUSYBOX/chmod/vtchmod.c}
mkdir -p "$root/build"
work=$(mktemp -d "$root/build/loong64.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
python3 "$root/scripts/loong64-debian.py" "$debs" "$work/debian"
src="$work/debian/usr"
dest="$work/overlay/ventoy"
tool="$work/tools/tool"
mkdir -p "$dest"/{busybox,loongarch64} "$tool/vtoytool/00"

if [[ -z ${1:-} ]]; then
    bash "$vtoytool_src/build.sh" "$work/bin"
    set -- "$work/bin/vtoytool_l64"
fi
install -m755 "$1" "$tool/vtoytool/00/vtoytool_l64"
install -m755 cpio_x86/ventoy/tool/*.sh "$tool/"
# init_chain runs before the ISO's /init and libraries are available.
loongarch64-linux-gnu-gcc -Os -static -s -D_FILE_OFFSET_BITS=64 \
    "$root/LZIP/smallz4cat.c" -o "$tool/lz4cat"
loongarch64-linux-gnu-gcc -Os -static -s "$vtchmod_src" -o "$dest/busybox/vtchmodl64"
install -m755 "$src/bin/busybox" "$dest/busybox/busybox"
install -m755 "$src/bin/busybox" "$dest/busybox/l64"
xz -c -9 --check=crc64 "$src/bin/busybox" > "$dest/busybox/busyboxl64.xz"
cat > "$dest/busybox/xzminidecl64" <<'XZ'
#!/ventoy/busybox/ash
exec /ventoy/busybox/busybox xzcat "$@"
XZ

# Keep the ISO's own loader and /lib intact.
install -m755 "$src/sbin/dmsetup" "$dest/loongarch64/dmsetup"
while read -r sha name; do
    case "$name" in busybox|dmsetup) continue ;; esac
    install -m755 "$src/lib/loongarch64-linux-gnu/$name" "$dest/loongarch64/$name"
done < loongarch64-debian-files.sha256
cat > "$tool/dmsetupla64" <<'DM'
#!/ventoy/busybox/ash
dir=/ventoy/loongarch64
exec "$dir/ld-linux-loongarch-lp64d.so.1" --inhibit-cache --library-path "$dir" "$dir/dmsetup" "$@"
DM
chmod 755 "$dest/busybox/xzminidecl64" "$tool/dmsetupla64"
(cd "$work/tools"; find tool | cpio -o -H newc --owner=root:root | xz -9 > "$dest/tool.cpio.xz")
(cd "$work/overlay"; find . | cpio -o -H newc --owner=root:root) > "$work/ventoy_loongarch64.cpio"
install -m644 "$work/ventoy_loongarch64.cpio" .
