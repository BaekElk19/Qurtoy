#!/usr/bin/env python3
"""Assemble the Windows release package from verified Linux materials and two Windows builds."""
from pathlib import Path
import hashlib
import os
import subprocess
import sys
import tempfile
import zipfile

root = Path(__file__).resolve().parents[1]
install = Path(sys.argv[2]).resolve() if len(sys.argv)>2 else root/"INSTALL"
template = root/"Ventoy2Disk/windows_make_disk_package"
win = Path(sys.argv[1]).resolve()
version = (install/"ventoy/version").read_text().strip()
prefix = "qurtoy-"+version
output = win/(prefix+"-windows.zip")
readme = f"""Qurtoy {version}
本版基于 Ventoy 1.1.19，提供 x86、ARM64、龙芯 LoongArch64 与实验性 MIPS64EL UEFI 引导。昆仑实体主板与真实 UOS 安装器/桌面仍在持续实测中。
请完整解压。64 位 Windows 使用 Ventoy2Disk_X64.exe，32 位使用 Ventoy2Disk.exe。
请先备份数据并核对目标 U 盘。全新安装会清空该盘，按制盘工具提示完成激活。
将对应架构的 ISO 放入第一分区。昆仑 LoongArch64 兼容入口见 loongarch64-kunlun/。
如遇兼容性问题，请在 GitHub 反馈机型、固件、启动模式、ISO 文件名和最后画面。
龙芯 LoongArch64 如停在黑框，请拍下最后一行 Qurtoy LA 阶段编号。
手动放过第一分区备用入口的用户，升级时请同步更新该入口，避免继续加载旧版引导文件。
MIPS64 若失败请拍下 MIPS64 EFI、EFI first、EFI last、largest heap block 和 relocation failed 的内容。
LoongArch64 的 BusyBox、dmsetup 等来自 Debian loong64。软件包清单见 License/loongarch64-debian/，配套源码包摘要见 materials.txt。
复制许可和声明见 COPYING 和 License/。
"""
cache = Path(os.environ.get("QURTOY_DEBIAN_DIR") or root/"build/debian-loong64")
subprocess.run([sys.executable, root/"scripts/loong64-debian.py", cache], check=True)
with tempfile.TemporaryDirectory(dir=win) as temp:
    path = Path(temp)/output.name
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        def add(source, name):
            if not source.is_file() or source.is_symlink():
                raise ValueError(f"invalid file {source}")
            z.write(source, prefix+"/"+str(name))
        add(win/"windows-build.json", "windows-build.json")
        for exe in ("Ventoy2Disk.exe", "Ventoy2Disk_X64.exe"):
            add(win/exe, exe)
        for name in ("VentoyPlugson.exe", "VentoyVlnk.exe", "ventoy/languages.json", "ventoy/plugson.tar.xz"):
            add(template/name, name)
        add(template/"altexe/VentoyPlugson_X64.exe", "VentoyPlugson_X64.exe")
        manifest = (install/".qurtoy-materials-manifest").read_text().splitlines()
        hashes = dict(line.split()[1:] for line in manifest if line.startswith("sha256 "))
        for name in ("boot/boot.img", "boot/core.img.xz", "ventoy/version", "ventoy/ventoy.disk.img.xz"):
            data = (install/name).read_bytes()
            if hashlib.sha256(data).hexdigest() != hashes[name]:
                raise ValueError("Stale installation material "+name)
            z.writestr(prefix+"/"+name,data)
        for f in sorted((template/"plugin").rglob("*")):
            if f.is_file():
                add(f, f.relative_to(template))
        fallback = Path(temp)/"fallback"
        subprocess.run(["bash",root/"INSTALL/qurtoy_kunlun_payload.sh",fallback],check=True)
        for f in sorted(fallback.rglob("*")):
            if f.is_file():
                add(f, f.relative_to(fallback))
        add(root/"COPYING", "COPYING")
        for f in sorted((root/"License").rglob("*")):
            if f.is_file():
                add(f, f.relative_to(root))
        add(install/".qurtoy-materials-manifest","materials.txt")
        z.writestr(prefix+"/README.txt", readme.replace("\n", "\r\n").encode("utf-8-sig"))
    subprocess.run([sys.executable, root/"scripts/test-boot-regressions.py", path, install], check=True)
    path.replace(output)
print(output)
