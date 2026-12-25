#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
out=${1:-../build/qurtoy-runtime/tools}
mkdir -p "$out"
build() {
    local arch=$1 cc=$2 macro=$3 strip=$4
    shift 4
    "$cc" -Os -static -D"$macro" -D_FILE_OFFSET_BITS=64 -DBUILD_VTOY_TOOL \
        "$@" ./*.c BabyISO/*.c -IBabyISO -o "$out/vtoytool_$arch"
    "$strip" --strip-all "$out/vtoytool_$arch"
}
mips=mips64el-linux-gnuabi64-gcc
command -v "$mips" >/dev/null || mips+=-12
build 64 gcc VTOY_X86_64 strip
build 32 i686-linux-gnu-gcc VTOY_I386 i686-linux-gnu-strip
build aa64 aarch64-linux-gnu-gcc VTOY_AA64 aarch64-linux-gnu-strip
build m64e "$mips" VTOY_MIPS64 mips64el-linux-gnuabi64-strip -mips64r2 -mabi=64
build l64 loongarch64-linux-gnu-gcc VTOY_LOONGARCH64 loongarch64-linux-gnu-strip
file "$out"/vtoytool_*
