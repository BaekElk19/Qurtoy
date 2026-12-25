#!/usr/bin/env python3
"""Verify built files, final FAT image or Windows ZIP against source-built outputs."""
import hashlib
import json
import lzma
import os
import runpy
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / "INSTALL"
RECEIPT = INSTALL / ".qurtoy-runtime.json"
ARCH = {"arm64": {"aa64": "aarch64"}, "mips64": {"m64e": "mips64el"},
        "loongarch64": {"l64": "loongarch64"}, "x86": {"32": "i386", "64": "x86_64"}}
MACHINES = {"aa64": 0xaa64, "ia32": 0x14c, "x64": 0x8664, "loongarch64": 0x6264}
APP = "EDK2/edk2_mod/edk2-edk2-stable201911/MdeModulePkg/Application/"
SOURCES = ("LZIP/smallz4cat.c", "License/license-smallz4.txt", "VtoyTool/*.c", "VtoyTool/*.h", "VtoyTool/BabyISO/*.[ch]", "VtoyTool/build.sh",
           "IMG/loongarch64-*.sha256", "IMG/loongarch64-debian-inputs.tsv", "scripts/loong64-debian.py",
           "License/loongarch64-debian/*", APP+"Ventoy/*", APP+"VtoyUtil/*", "EDK2/build-apps.sh", "EDK2/efifs-ventoy.patch", "IMG/mk*cpio.sh",
           "IMG/cpio*/**/*", "IMG/vtloopex/**/*", "IMG/mkloopex.sh", "scripts/build-runtime.sh", "scripts/test-efi-layout.c",
           "scripts/check-runtime.py", "scripts/test-efi-drivers.py", "scripts/test-mips-relocator.py", "BUSYBOX/chmod/vtchmod.c")
GRUB = ["EFI/BOOT/"+name for name in ("BOOTMIPS.EFI", "BOOTAA64.EFI", "BOOTLOONGARCH64.EFI",
                                       "BOOTLOONGARCH.EFI", "grubia32_real.efi", "grubx64_real.efi")]
GRUB_STAMP = INSTALL / ".qurtoy-grub.json"

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def inputs(patterns=SOURCES):
    h = hashlib.sha256()
    for pattern in patterns:
        for path in sorted(ROOT.glob(pattern)):
            if path.is_file() or path.is_symlink():
                data = os.readlink(path).encode() if path.is_symlink() else path.read_bytes()
                h.update(str(path.relative_to(ROOT)).encode()+b"\0"+hashlib.sha256(data).digest())
    return h.hexdigest()

def grub_state():
    return {"source": inputs(("GRUB2/MOD_SRC/grub-2.14/**/*", "GRUB2/buildgrub.sh")),
            "built": {p: digest((INSTALL/p).read_bytes()) for p in GRUB}}

def unpack(data):
    pos = 0
    files = {}
    while data[pos:pos+6] in (b"070701", b"070702"):
        hdr = [int(data[i:i+8], 16) for i in range(pos+6, pos+110, 8)]
        pos += 110
        name = data[pos:pos+hdr[11]-1].decode().removeprefix("./")
        pos = (pos+hdr[11]+3) & ~3
        if name == "TRAILER!!!":
            return files
        require(name not in files and pos+hdr[6] <= len(data), "bad cpio entry "+name)
        files[name] = (hdr[1], data[pos:pos+hdr[6]])
        pos = (pos+hdr[6]+3) & ~3
    raise ValueError("truncated newc archive")

def probe(data, cpu):
    """Run the actual initramfs command against a synthetic disk under QEMU's -L."""
    emu = str(Path(os.environ.get("QURTOY_QEMU_DIR") or "") / ("qemu-"+cpu))
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        tool = root/"vtoytool"
        tool.write_bytes(data)
        tool.chmod(0o700)
        for subdir in ("sys/block/sdtest", "sys/class/block/sdtest2", "dev"):
            (root/subdir).mkdir(parents=True)
        (root/"sys/block/sdtest/size").write_text("4000000\n")
        mbr = bytearray(512)
        mbr[0x180:0x190] = bytes(range(16))
        mbr[0x1b8:0x1bc] = b"test"
        disk = root/"dev/sdtest"
        disk.write_bytes(mbr)
        param = bytearray(512)
        struct.pack_into("<IHH8s", param, 0, 0x77772020, 0x2e77, 0x6576, b"ntoy.net")
        param[17:33] = mbr[0x180:0x190]
        struct.pack_into("<QHH", param, 33, 4000000*512, 1, 0)
        param[45:53] = b"/uos.iso"
        param[481:485] = b"test"
        param[16] = (-sum(param)) & 255
        (root/"param").write_bytes(param)
        for n in (131072, 65536, 8192, 131073, 0, 4295098368, None):
            if n is None:
                n = 131072
                mbr[0x180] ^= 1
                disk.write_bytes(mbr)
            (root/"sys/class/block/sdtest2/size").write_text(f"{n}\n")
            valid = n in (131072, 65536, 8192) and not mbr[0x180]
            # QEMU -L redirects openat but some versions do not redirect faccessat.
            p = subprocess.run(["unshare", "-Urm", "--propagation", "private",
                                "sh", "-ec", 'mount --bind "$1/sys" /sys; shift; exec "$@"',
                                "probe", root, emu, "-L", root, tool, "vtoydump", "-f", root/"param"],
                               timeout=10, capture_output=True, text=True)
            require(p.returncode == (0 if valid else 1) and
                    p.stdout == ("/dev/sdtest#exfat#/uos.iso\n" if valid else ""),
                    f"{cpu} discovery failed: size={n} rc={p.returncode} {p.stdout!r} {p.stderr}")
    print("PASS", cpu, "vtoydump 64/32/4 MiB, invalid sizes and mismatched GUID", digest(data))

def check_loongarch(outer, nested, probe_tools):
    files = unpack(outer)
    require(all(k in ("", ".", "ventoy") or k.startswith("ventoy/") for k in files),
            "loong64 data outside /ventoy")
    bb = "ventoy/busybox/"
    lib = "ventoy/loongarch64/"
    lock = (ROOT/"IMG/loongarch64-debian-files.sha256").read_text().splitlines()
    for line in lock:
        sha, name = line.split()
        path = bb+name if name == "busybox" else lib+name
        mode, data = files[path]
        require(mode & 0o111 and digest(data) == sha, "Debian payload mismatch "+name)
    busy = files[bb+"busybox"][1]
    require(files[bb+"l64"][1] == busy and files[bb+"l64"][0] & 0o111 and
            lzma.decompress(files[bb+"busyboxl64.xz"][1]) == busy, "wrong LoongArch64 ash")
    require(nested["tool/dmsetupla64"][0] & 0o111 and
            b"--library-path" in nested["tool/dmsetupla64"][1], "wrong dmsetup launcher")
    mode, decoder = nested.get("tool/lz4cat", (0, b""))
    require(mode & 0o111 and decoder[:6] == b"\x7fELF\x02\x01" and
            decoder[18:20] == struct.pack("<H", 258), "missing or invalid loong64 lz4cat")
    if not probe_tools:
        return
    emu = str(Path(os.environ.get("QURTOY_QEMU_DIR") or "")/"qemu-loongarch64")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, (mode, data) in files.items():
            if name.startswith(lib) or name in (bb+"busybox", bb+"l64"):
                f = root/("ash" if name == bb+"l64" else Path(name).name)
                f.write_bytes(data)
                f.chmod(0o755)
        def run(*args, stdin=b""):
            return subprocess.run([emu, *args], input=stdin, check=True, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, timeout=30).stdout
        require(run(root/"ash", "-c", "echo BOOT").strip() == b"BOOT", "ash entry broken")
        apps = run(root/"busybox", "--list").splitlines()
        require(all(a in apps for a in (b"ash", b"sh", b"cpio", b"xz", b"hexdump")), "BusyBox applets")
        require(run(root/"busybox", "xzcat", stdin=files["ventoy/tool.cpio.xz"][1]) ==
                lzma.decompress(files["ventoy/tool.cpio.xz"][1]), "BusyBox tool unpack")
        # init_chain uses a filename and the legacy 02 21 4c 18 format.
        # Cross an 8 MiB legacy block boundary to catch truncated output.
        exe = root/"lz4cat"
        exe.write_bytes(decoder)
        exe.chmod(0o755)
        sample = b"070701" + bytes(range(256)) * 32769 + b"TRAILER!!!"
        compressed = subprocess.check_output(["lz4", "-l", "-c"], input=sample, timeout=30)
        archive = root/"initrd000.xx"
        archive.write_bytes(compressed)
        require(compressed[:4] == bytes.fromhex("02214c18") and run(exe, archive) == sample,
                "loong64 legacy LZ4 decode failed")
        print("PASS loong64 lz4cat legacy multiblock", digest(decoder))
        loader = root/"ld-linux-loongarch-lp64d.so.1"
        require(b"Usage:" in run(loader, "--inhibit-cache", "--library-path", root,
                                 root/"dmsetup", "help"), "dmsetup loader failed")
        print("PASS Debian loong64 ash, BusyBox applets, nested xzcat and private dmsetup")


def inspect(get, stage=None, run_tools=False):
    result = {}
    for arch, machines in ARCH.items():
        name = "ventoy/ventoy_"+arch+".cpio"
        outer = get(name)
        nested = unpack(lzma.decompress(unpack(outer)["ventoy/tool.cpio.xz"][1]))
        if arch == "loongarch64":
            check_loongarch(outer, nested, stage or run_tools)
        paths = {k for k in nested if k.startswith("tool/vtoytool/") and "/vtoytool_" in k}
        expected = {"tool/vtoytool/00/vtoytool_"+s for s in machines}
        require(paths == expected, f"{arch}: unexpected or missing tools {paths ^ expected}")
        for suffix, cpu in machines.items():
            key = "tool/vtoytool/00/vtoytool_"+suffix
            mode, data = nested[key]
            require(mode & 0o111 and data[:4] == b"\x7fELF", "invalid tool "+key)
            if stage:
                require(data == (stage/"tools"/Path(key).name).read_bytes(), "stale tool "+key)
            if stage or run_tools:
                probe(data, cpu)
            result[key] = digest(data)
        result[name] = digest(outer)
    for suffix, machine in MACHINES.items():
        for app in ("ventoy", "vtoyutil"):
            name = f"ventoy/{app}_{suffix}.efi"
            data = get(name)
            offset = struct.unpack_from("<I", data, 60)[0]
            require(data[offset:offset+4] == b"PE\0\0" and
                    struct.unpack_from("<H", data, offset+4)[0] == machine and
                    struct.unpack_from("<H", data, offset+24+68)[0] == 10, "bad EFI "+name)
            if app == "ventoy":
                require("Qurtoy: unexpected MBR layout".encode("utf-16le") in data,
                        "legacy EFI "+name)
            if stage:
                require(data == (stage/"efi"/Path(name).name).read_bytes(), "stale EFI "+name)
            result[name] = digest(data)
    name = "ventoy/iso9660_aa64.efi"
    data = get(name)
    offset = struct.unpack_from("<I", data, 60)[0]
    require(data[offset:offset+4] == b"PE\0\0" and
            struct.unpack_from("<H", data, offset+4)[0] == MACHINES["aa64"] and
            struct.unpack_from("<H", data, offset+24+68)[0] == 11, "bad EFI driver "+name)
    if stage:
        require(data == (stage/"efi"/Path(name).name).read_bytes(), "stale EFI driver "+name)
    result[name] = digest(data)
    for name in ["ventoy/ventoy.cpio", "ventoy/vtloopex.cpio"]:
        result[name] = digest(get(name))
    return result

def verify_image(blob):
    receipt = json.loads(RECEIPT.read_text())
    require(inputs() == receipt["source"], "runtime source changed since build")
    grub = json.loads(GRUB_STAMP.read_text())
    require(grub_state() == grub, "GRUB sources or boot files changed since build")
    with tempfile.TemporaryDirectory() as temp:
        img = Path(temp)/"fat.img"
        raw = lzma.decompress(blob)
        require(len(raw) == 64*1024**2, "expected 64 MiB FAT")
        img.write_bytes(raw)
        def read(path):
            return subprocess.check_output(["mcopy", "-i", img, "::/"+path, "-"])
        built = inspect(read)
        for key in sorted(built.keys() | receipt["built"].keys()):
            require(built.get(key) == receipt["built"].get(key), "stale runtime "+key)
        for path, sha in grub["built"].items():
            require(digest(read(path)) == sha, "stale GRUB "+path)
        require(read("grub/grub.cfg") == (INSTALL/"grub/grub.cfg").read_bytes(), "stale grub.cfg")
    print("PASS final FAT: five tested helpers, eight EFI apps, six boot files, grub.cfg, ARM64 ISO9660", digest(blob))

def verify_zip(path, materials=INSTALL):
    with zipfile.ZipFile(path) as z:
        files = z.namelist()
        require(len({n.casefold() for n in files}) == len(files), "duplicate ZIP members")
        version = (materials/"ventoy/version").read_text().strip()
        prefix = "qurtoy-"+version+"/"
        require(all(n.startswith(prefix) and ".." not in n.split("/") and "\\" not in n for n in files),
                "wrong package root or version")
        require(('set VENTOY_VERSION="'+version+'"') in (INSTALL/"grub/grub.cfg").read_text(),
                "version differs from grub.cfg")
        manifest = z.read(prefix+"materials.txt")
        require(manifest == (materials/".qurtoy-materials-manifest").read_bytes(), "ZIP mismatch materials.txt")
        for field, expected in (
            ("source_loongarch64_lock_sha256", digest((ROOT/"IMG/loongarch64-debian-inputs.tsv").read_bytes())),
            ("source_loongarch64_tar_sha256", (ROOT/"IMG/loongarch64-source.sha256").read_text().split()[0])):
            require((field+" "+expected).encode() in manifest.splitlines(), "wrong "+field)
        for notice in (ROOT/"License/loongarch64-debian").iterdir():
            require(z.read(prefix+notice.relative_to(ROOT).as_posix()) == notice.read_bytes(),
                    "ZIP mismatch "+notice.name)
        recipe = runpy.run_path(str(ROOT/"scripts/build-windows.py"))
        receipt = json.loads(z.read(prefix+"windows-build.json"))
        require(receipt["source"] == recipe["source_hash"](), "Windows source changed since build")
        for exe, machine in (("Ventoy2Disk.exe",0x14c), ("Ventoy2Disk_X64.exe",0x8664)):
            data = z.read(prefix+exe)
            require(digest(data) == receipt["built"][exe], "stale Windows build "+exe)
            offset = struct.unpack_from("<I", data, 60)[0]
            require(data[offset:offset+6] == b"PE\0\0"+struct.pack("<H",machine), "wrong platform "+exe)
            require(version.encode("utf-16le") in data, "wrong version "+exe)
        for key in ("boot/boot.img", "boot/core.img.xz", "ventoy/version", "ventoy/ventoy.disk.img.xz"):
            require(z.read(prefix+key) == (materials/key).read_bytes(), "ZIP mismatch "+key)
        boot = "EFI/BOOT/BOOTLOONGARCH64.EFI"
        require(z.read(prefix+"loongarch64-kunlun/"+boot) == (INSTALL/boot).read_bytes(),
                "stale first-partition fallback")
        verify_image(z.read(prefix+"ventoy/ventoy.disk.img.xz"))
    print("PASS ZIP", path)

def main():
    arg = sys.argv[1]
    if arg == "--inputs":
        print(inputs())
    elif arg == "--record-grub":
        state = grub_state()
        require(b"MIPS64 EFI largest=" in (INSTALL/GRUB[0]).read_bytes(), "stale BOOTMIPS")
        GRUB_STAMP.write_text(json.dumps(state, indent=2, sort_keys=True)+"\n")
    elif arg == "--record":
        stage = Path(sys.argv[2])
        source = (stage/"inputs").read_text().strip()
        built = inspect(lambda key: (INSTALL/key).read_bytes(), stage)
        require(source == inputs(), "sources changed during build")
        RECEIPT.write_text(json.dumps({"source": source, "built": built}, indent=2, sort_keys=True)+"\n")
    elif arg == "--probe":
        inspect_local = lambda name: (INSTALL/name).read_bytes()
        checked = inspect(inspect_local, run_tools=True)
        require(checked == json.loads(RECEIPT.read_text())["built"], "installed payload differs")
    elif arg.endswith(".zip"):
        verify_zip(Path(arg), Path(sys.argv[2]) if len(sys.argv)>2 else INSTALL)
    else:
        verify_image(Path(arg).read_bytes())

if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, struct.error, zipfile.BadZipFile, OSError, subprocess.SubprocessError, lzma.LZMAError) as error:
        sys.exit(f"Qurtoy verification failed: {error}")
