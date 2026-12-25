"Verify the pinned loong64 binaries, source archives and packaged notices."
from pathlib import Path
import hashlib
import subprocess
import sys
import tarfile

root = Path(__file__).resolve().parents[1]
lock = root / "IMG/loongarch64-debian-inputs.tsv"
notices = root / "License/loongarch64-debian"
cache = Path(sys.argv[1]).resolve()
source = cache / "source.tar"
archive_hash = (root / "IMG/loongarch64-source.sha256").read_text().split()[0]

def check(data, expected, label):
    if hashlib.sha256(data).hexdigest() != expected:
        sys.exit("Debian SHA-256 mismatch: " + label)

if not source.is_file():
    sys.exit("Missing Debian loong64 companion source.tar in " + str(cache))
check(source.read_bytes(), archive_hash, source.name)
packages = []
with tarfile.open(source) as tar:
    if tar.extractfile(lock.name).read() != lock.read_bytes():
        sys.exit("Wrong loong64 source manifest")
    for line in lock.read_text().splitlines():
        name, sha, url, package, version = line.split("\t")
        if name.endswith(".deb"):
            binary = cache / name
            if not binary.is_file():
                sys.exit("Missing Debian input " + name)
            check(binary.read_bytes(), sha, name)
            packages.append(binary)
        else:
            check(tar.extractfile("debian-source/" + name).read(), sha, name)
    for member in tar.getmembers():
        if member.isfile() and member.name.startswith("License/"):
            if (notices / Path(member.name).name).read_bytes() != tar.extractfile(member).read():
                sys.exit("Wrong Debian notice " + member.name)
if len(sys.argv) == 3:
    for binary in packages:
        subprocess.run(["dpkg-deb", "-x", binary, sys.argv[2]], check=True)
print("PASS Debian loong64: verified", len(packages), "binary packages, corresponding sources and notices", archive_hash)
