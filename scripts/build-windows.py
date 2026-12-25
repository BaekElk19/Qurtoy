"""Build both disk installers with Visual Studio from the adjacent source tree."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]/"Ventoy2Disk"
EXES = {"Win32": "Ventoy2Disk.exe", "x64": "Ventoy2Disk_X64.exe"}

def source_hash():
    h = hashlib.sha256()
    paths = [ROOT/"Ventoy2Disk.sln"] + [
        p for p in (ROOT/"Ventoy2Disk").rglob("*")
        if p.is_file() and p.suffix.lower() in
        {".c", ".cpp", ".h", ".rc", ".ico", ".manifest", ".vcxproj", ".props", ".targets"}
        and not set(p.relative_to(ROOT).parts) & {"Release", "Debug"}]
    for p in sorted(paths, key=lambda p:p.relative_to(ROOT).as_posix()):
        h.update(p.relative_to(ROOT).as_posix().encode()+b"\0"+hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()

def main():
    output = Path(sys.argv[1]).resolve()
    output.mkdir(parents=True, exist_ok=True)
    source = source_hash()
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        stage = Path(tmp)
        built = {}
        for arch, name in EXES.items():
            subprocess.run(["MSBuild.exe", ROOT/"Ventoy2Disk.sln", "/t:Rebuild",
                            "/p:Configuration=Release", "/p:Platform="+arch,
                            "/p:PlatformToolset=v143", "/verbosity:minimal"], check=True)
            path = ROOT/("x64" if arch=="x64" else "")/"Release"/name
            shutil.copyfile(path, stage/name)
            built[name] = hashlib.sha256((stage/name).read_bytes()).hexdigest()
        if source_hash() != source:
            raise RuntimeError("Windows sources changed during build")
        for name in built:
            (stage/name).replace(output/name)
        (output/"windows-build.json").write_text(
            json.dumps({"built":built,"source":source},sort_keys=True,indent=2)+"\n",encoding="utf-8")
        print("PASS Windows Rebuild",source,built)

if __name__ == "__main__":
    main()
