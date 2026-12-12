#!/usr/bin/env bash

pack_grub_runtime_data() {
    local grub_runtime_dir=$1
    local vtlang
    local vtlangname
    local vtlangtitle

    (
        cd "$grub_runtime_dir"

        if [ -d help ]; then
            rm -f help.tar.gz
            tar czf help.tar.gz ./help/
            rm -rf ./help
        fi

        if [ -d menu ]; then
            : > menulang.cfg

            vtlangtitle=$(grep VTLANG_LANGUAGE_NAME menu/zh_CN.json | awk -F\" '{print $4}')
            echo "menuentry \"zh_CN  -  $vtlangtitle\" --class=menu_lang_item --class=debug_menu_lang --class=F5tool {" >> menulang.cfg
            echo "    vt_load_menu_lang zh_CN" >> menulang.cfg
            echo "}" >> menulang.cfg

            find menu -maxdepth 1 -type f -name '*.json' -printf '%f\n' | grep -v '^zh_CN\.json$' | sort | while read -r vtlang; do
                vtlangname=${vtlang%.*}
                vtlangtitle=$(grep VTLANG_LANGUAGE_NAME "menu/$vtlang" | awk -F\" '{print $4}')
                echo "menuentry \"$vtlangname  -  $vtlangtitle\" --class=menu_lang_item --class=debug_menu_lang --class=F5tool {" >> menulang.cfg
                echo "    vt_load_menu_lang $vtlangname" >> menulang.cfg
                echo "}" >> menulang.cfg
            done

            echo "menuentry \"\$VTLANG_RETURN_PREVIOUS\" --class=vtoyret VTOY_RET {" >> menulang.cfg
            echo "        echo \"Return ...\"" >> menulang.cfg
            echo "}" >> menulang.cfg

            rm -f menu.tar.gz
            tar czf menu.tar.gz ./menu/
            rm -rf ./menu
        fi
    )
}

qurtoy_populate_vtoyefi_payload() {
    local dst=$1

    mkdir -p "$dst/grub" "$dst/tool"
    cp ./grub/grub.cfg "$dst/grub/"
    find ./grub -mindepth 1 -maxdepth 1 ! -name grub.cfg -exec cp -r {} "$dst/grub/" \;

    mkdir -p "$dst/ventoy"
    find ./ventoy -mindepth 1 -maxdepth 1 \
        ! -name ventoy.disk.img \
        ! -name ventoy.disk.img.xz \
        ! -name version \
        -exec cp -r {} "$dst/ventoy/" \;

    if [ -e "$dst/ventoy/ventoy.disk.img" ] || [ -e "$dst/ventoy/ventoy.disk.img.xz" ] || [ -e "$dst/ventoy/version" ]; then
        echo "ERROR: generated VTOYEFI payload contains installer-only ventoy image files." >&2
        exit 1
    fi

    cp -r ./EFI "$dst/"
    cp ./tool/ENROLL_THIS_KEY_IN_MOKMANAGER.cer "$dst/"

    dd status=none bs=1024 count=16 if=./tool/i386/vtoycli of="$dst/tool/mount.exfat-fuse_i386"
    dd status=none bs=1024 count=16 if=./tool/x86_64/vtoycli of="$dst/tool/mount.exfat-fuse_x86_64"
    dd status=none bs=1024 count=16 if=./tool/aarch64/vtoycli of="$dst/tool/mount.exfat-fuse_aarch64"
    cp ./tool/create_ventoy_iso_part_dm.sh "$dst/tool/"

    rm -f "$dst"/grub/i386-pc/*.img
    pack_grub_runtime_data "$dst/grub"
    rm -rf "$dst/grub/mips64el-efi"
    rm -f "$dst/EFI/BOOT/BOOTMIPS.EFI"
    rm -f "$dst/ventoy/ventoy_mips64.cpio"

    if find "$dst" \( -iname '*mips*' -o -path '*/mips64el-efi*' \) | grep -q .; then
        echo "ERROR: generated VTOYEFI payload still contains MIPS files." >&2
        exit 1
    fi

    for file in \
        grub/arm64-efi/normal.mod \
        EFI/BOOT/BOOTAA64.EFI \
        ventoy/ventoy_arm64.cpio \
        grub/loongarch64-efi/normal.mod \
        EFI/BOOT/BOOTLOONGARCH64.EFI \
        ventoy/ventoy_loongarch64.cpio
    do
        if ! [ -e "$dst/$file" ]; then
            echo "ERROR: generated VTOYEFI payload missing multi-arch file: $file" >&2
            exit 1
        fi
    done
}
