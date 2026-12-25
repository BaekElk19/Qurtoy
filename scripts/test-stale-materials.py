"""Regression check. Supply a 1.0.6 ventoy.disk.img.xz and the candidate Windows ZIP."""
from pathlib import Path
import lzma
import subprocess
import sys
import tempfile
import zipfile

root = Path(__file__).resolve().parents[1]
checker = root/"scripts/check-runtime.py"
before, candidate = map(Path, sys.argv[1:])

def reject(path, reason):
    p = subprocess.run([sys.executable, checker, path], text=True, capture_output=True)
    if not p.returncode or "Qurtoy verification failed:" not in p.stderr or reason not in p.stderr:
        sys.exit("Unexpected check result for "+reason+" "+p.stderr+p.stdout)
    print("PASS rejected",p.stderr.strip())

subprocess.run([sys.executable,checker,candidate],check=True)
with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(candidate) as z:
    temp = Path(tmp)
    old, new = temp/"old.img", temp/"new.img"
    old.write_bytes(lzma.decompress(before.read_bytes()))
    prefix = z.namelist()[0].split("/")[0]+"/"
    raw = lzma.decompress(z.read(prefix+"ventoy/ventoy.disk.img.xz"))
    for name, reason in (("ventoy/ventoy_arm64.cpio","arm64"),
                         ("ventoy/ventoy_loongarch64.cpio","loong64"),
                         ("ventoy/ventoy_aa64.efi","legacy EFI"),
                         ("ventoy/iso9660_aa64.efi","stale runtime ventoy/iso9660_aa64.efi"),
                         ("EFI/BOOT/BOOTMIPS.EFI","stale GRUB")):
        new.write_bytes(raw)
        subprocess.run(["mcopy","-oi",old,"::/"+name,temp/"item"],check=True)
        subprocess.run(["mcopy","-oi",new,temp/"item","::/"+name],check=True)
        changed = temp/"changed.img.xz"
        changed.write_bytes(lzma.compress(new.read_bytes(),preset=1))
        reject(changed,reason)
    # Same file set, no extra legacy paths. A stale binary alone must fail admission.
    arm = "ventoy/ventoy_arm64.cpio"
    nested = "ventoy/tool.cpio.xz"
    helper = "tool/vtoytool/00/vtoytool_aa64"
    for folder, img in (("old",old),("current",new)):
        stage = temp/folder
        stage.mkdir()
        if img == new:
            new.write_bytes(raw)
        outer = subprocess.check_output(["mcopy","-i",img,"::/"+arm,"-"])
        subprocess.run(["cpio","-id","--quiet"], input=outer,cwd=stage,check=True)
        (stage/"parts").mkdir()
        subprocess.run(["cpio","-id","--quiet"],input=lzma.decompress((stage/nested).read_bytes()),
                       cwd=stage/"parts", check=True)
    stage = temp/"current"
    (stage/"parts"/helper).write_bytes((temp/"old/parts"/helper).read_bytes())
    def archive(base, name):
        names = subprocess.check_output(["find",name,"-print0"], cwd=base)
        return subprocess.check_output(["cpio","-0o","-H","newc","--quiet"],cwd=base,input=names)
    (stage/nested).write_bytes(lzma.compress(archive(stage/"parts","tool")))
    (temp/"item").write_bytes(archive(stage,"ventoy"))
    subprocess.run(["mcopy","-oi",new,temp/"item","::/"+arm],check=True)
    changed.write_bytes(lzma.compress(new.read_bytes(),preset=1))
    reject(changed,"stale runtime "+helper)
    for swap in ("Ventoy2Disk.exe","ventoy/ventoy.disk.img.xz","materials.txt",
                 "License/loongarch64-debian/busybox-static.copyright"):
        with zipfile.ZipFile(temp/"changed.zip","w") as out:
            for name in z.namelist():
                data = z.read(name)
                if name == prefix+swap:
                    data = data[:-1]+bytes([data[-1]^1])
                out.writestr(name,data)
        reject(temp/"changed.zip","stale Windows build" if swap.endswith(".exe") else "ZIP mismatch")
