#!/usr/bin/env python3
#
# Qurtoy USB authorization helper.
#
# This helper intentionally uses only Python stdlib APIs so it can run from the
# Linux Ventoy2Disk flow without adding installer dependencies.

import argparse
import datetime
import hashlib
import hmac
import os
import pathlib
import struct
import subprocess
import sys
import tempfile


AUTH_MAGIC = b"QTAUTH01"
MAINT_AUTH_MAGIC = b"QTMAINT1"
AUTH_VERSION = 1
AUTH_KEY = b"QURTOY_AUTH_DEV_KEY_2026_05_24"
MAINT_AUTH_KEY = b"QURTOY_MAINT_AUTH_DEV_KEY_2026_06_10"
ACTIVATION_KEY = b"QURTOY_ACTIVATION_CODE_KEY_2026_06_15"
AUTH_STRUCT = struct.Struct("<8sHHHH32sQ32sIQ64s32s")
AUTH_TAG_OFFSET = AUTH_STRUCT.size - 32


def die(message):
    print(f"qurtoy_auth: {message}", file=sys.stderr)
    return 1


def read_text(path):
    return pathlib.Path(path).read_text(encoding="utf-8").strip()


def disk_basename(disk):
    real = os.path.realpath(disk)
    base = os.path.basename(real)
    sys_path = pathlib.Path("/sys/class/block") / base
    if not sys_path.exists():
        raise RuntimeError(f"{real} is not a block disk")
    if (sys_path / "start").exists():
        raise RuntimeError(f"{real} is a partition, use the whole disk")
    return real, base


def partition_name(disk, number):
    real, base = disk_basename(disk)
    if base.startswith(("nvme", "mmcblk", "loop")):
        part = f"{real}p{number}"
    else:
        part = f"{real}{number}"
    if not pathlib.Path(part).exists():
        raise RuntimeError(f"partition not found: {part}")
    return part, os.path.basename(part)


def usb_identity(disk):
    real, base = disk_basename(disk)
    sys_path = (pathlib.Path("/sys/class/block") / base).resolve()
    cur = sys_path
    while str(cur) != "/":
        if (cur / "idVendor").exists() and (cur / "idProduct").exists():
            serial_path = cur / "serial"
            if not serial_path.exists() or not read_text(serial_path):
                raise RuntimeError(f"USB device has no descriptor serial: {cur}")
            return {
                "disk": real,
                "usb_sysfs_path": str(cur),
                "usb_vid": read_text(cur / "idVendor").lower(),
                "usb_pid": read_text(cur / "idProduct").lower(),
                "usb_serial": read_text(serial_path),
                "manufacturer": read_text(cur / "manufacturer") if (cur / "manufacturer").exists() else "",
                "product": read_text(cur / "product") if (cur / "product").exists() else "",
            }
        cur = cur.parent
    raise RuntimeError(f"cannot find USB descriptor node for {real}")


def part_table_type(disk):
    try:
        output = subprocess.check_output(
            ["udevadm", "info", "--query=property", f"--name={disk}"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        for line in output.splitlines():
            if line.startswith("ID_PART_TABLE_TYPE="):
                return line.split("=", 1)[1].strip().lower()
    except Exception:
        pass

    # Fallback: detect GPT protective MBR type at partition entry 1.
    with open(disk, "rb", buffering=0) as f:
        f.seek(450)
        marker = f.read(1)
    return "gpt" if marker == b"\xee" else "mbr"


def layout_identity(disk):
    real, base = disk_basename(disk)
    part1, part1_base = partition_name(real, 1)
    part2, part2_base = partition_name(real, 2)
    p1_start = int(read_text(f"/sys/class/block/{part1_base}/start"))
    p1_size = int(read_text(f"/sys/class/block/{part1_base}/size"))
    p2_start = int(read_text(f"/sys/class/block/{part2_base}/start"))
    p2_size = int(read_text(f"/sys/class/block/{part2_base}/size"))
    sectors = int(read_text(f"/sys/class/block/{base}/size"))
    style = part_table_type(real)
    layout = f"style={style};p1={p1_start},{p1_size};p2={p2_start},{p2_size}"
    return {
        "disk_size_bytes": sectors * 512,
        "part_style": style,
        "part1_start": p1_start,
        "part1_size": p1_size,
        "part2_start": p2_start,
        "part2_size": p2_size,
        "part_layout": layout,
        "part_layout_sha256": hashlib.sha256(layout.encode("ascii")).digest(),
    }


def build_auth(disk, features=0, expire_time=0):
    usb = usb_identity(disk)
    layout = layout_identity(disk)
    vid = int(usb["usb_vid"], 16)
    pid = int(usb["usb_pid"], 16)
    serial_hash = hashlib.sha256(usb["usb_serial"].encode("utf-8")).digest()
    reserved = bytes(64)
    payload = AUTH_STRUCT.pack(
        AUTH_MAGIC,
        AUTH_VERSION,
        AUTH_STRUCT.size,
        vid,
        pid,
        serial_hash,
        layout["disk_size_bytes"],
        layout["part_layout_sha256"],
        features,
        expire_time,
        reserved,
        bytes(32),
    )
    tag = hmac.new(AUTH_KEY, payload[:AUTH_TAG_OFFSET], hashlib.sha256).digest()
    auth = payload[:AUTH_TAG_OFFSET] + tag
    return auth, usb, layout, serial_hash, tag


def build_maint_auth(features=0, expire_time=0):
    payload = AUTH_STRUCT.pack(
        MAINT_AUTH_MAGIC,
        AUTH_VERSION,
        AUTH_STRUCT.size,
        0,
        0,
        bytes(32),
        0,
        bytes(32),
        features,
        expire_time,
        bytes(64),
        bytes(32),
    )
    tag = hmac.new(MAINT_AUTH_KEY, payload[:AUTH_TAG_OFFSET], hashlib.sha256).digest()
    return payload[:AUTH_TAG_OFFSET] + tag, tag


def find_mounted_source(source):
    try:
        output = subprocess.check_output(["findmnt", "-rn", "-S", source, "-o", "TARGET"], text=True)
        target = output.strip().splitlines()[0] if output.strip() else ""
        return pathlib.Path(target) if target else None
    except subprocess.CalledProcessError:
        return None


def write_auth(disk, output=None, expire_time=0):
    real, _ = disk_basename(disk)
    auth, usb, layout, serial_hash, tag = build_auth(real, expire_time=expire_time)

    if output:
        outpath = pathlib.Path(output)
        outpath.parent.mkdir(parents=True, exist_ok=True)
        outpath.write_bytes(auth)
        return auth, usb, layout, serial_hash, tag, outpath

    part2, _ = partition_name(real, 2)
    mountpoint = find_mounted_source(part2)
    mounted_here = False
    tmpdir = None

    if mountpoint is None:
        tmpdir = tempfile.TemporaryDirectory(prefix="qurtoy-vtoyefi-")
        mountpoint = pathlib.Path(tmpdir.name)
        subprocess.check_call(["mount", part2, str(mountpoint)])
        mounted_here = True

    try:
        outpath = mountpoint / "ventoy" / "qurtoy.auth"
        outpath.parent.mkdir(parents=True, exist_ok=True)
        outpath.write_bytes(auth)
        subprocess.check_call(["sync"])
    finally:
        if mounted_here:
            subprocess.call(["umount", str(mountpoint)])
            tmpdir.cleanup()

    return auth, usb, layout, serial_hash, tag, outpath


def write_maint_auth(disk=None, output=None, expire_time=0):
    auth, tag = build_maint_auth(expire_time=expire_time)

    if output:
        outpath = pathlib.Path(output)
        outpath.parent.mkdir(parents=True, exist_ok=True)
        outpath.write_bytes(auth)
        return tag, outpath

    if not disk:
        raise RuntimeError("write-maint requires a disk or --output")

    real, _ = disk_basename(disk)
    part2, _ = partition_name(real, 2)
    mountpoint = find_mounted_source(part2)
    mounted_here = False
    tmpdir = None

    if mountpoint is None:
        tmpdir = tempfile.TemporaryDirectory(prefix="qurtoy-vtoyefi-maint-")
        mountpoint = pathlib.Path(tmpdir.name)
        subprocess.check_call(["mount", part2, str(mountpoint)])
        mounted_here = True

    try:
        outpath = mountpoint / "ventoy" / "qurtoy.maint.auth"
        outpath.parent.mkdir(parents=True, exist_ok=True)
        outpath.write_bytes(auth)
        subprocess.check_call(["sync"])
    finally:
        if mounted_here:
            subprocess.call(["umount", str(mountpoint)])
            tmpdir.cleanup()

    return tag, outpath


def print_summary(usb, layout, serial_hash, tag, output=None):
    print(f"disk={usb['disk']}")
    print(f"usb_sysfs_path={usb['usb_sysfs_path']}")
    print(f"usb_vid={usb['usb_vid']}")
    print(f"usb_pid={usb['usb_pid']}")
    print(f"usb_serial={usb['usb_serial']}")
    print(f"usb_serial_sha256={serial_hash.hex()}")
    print(f"manufacturer={usb['manufacturer']}")
    print(f"product={usb['product']}")
    print(f"disk_size_bytes={layout['disk_size_bytes']}")
    print(f"part_layout={layout['part_layout']}")
    print(f"part_layout_sha256={layout['part_layout_sha256'].hex()}")
    print(f"auth_tag={tag.hex()}")
    if output:
        print(f"auth_file={output}")


def parse_expire_time(value):
    if not value:
        return 0
    if value.isdigit():
        return int(value)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.datetime.strptime(value, fmt)
            if fmt == "%Y-%m-%d":
                dt = dt.replace(hour=23, minute=59, second=59)
            return int(dt.astimezone().timestamp())
        except ValueError:
            pass
    raise RuntimeError("expire time must be unix seconds, YYYY-MM-DD, or YYYY-MM-DD HH:MM:SS")


def verify_activation_code(code):
    parts = code.strip().split("-")
    if len(parts) != 3 or parts[0] != "QTA1" or len(parts[1]) != 16 or len(parts[2]) != 64:
        raise RuntimeError("invalid activation code format")
    expire_time = int(parts[1], 16)
    if parts[1] != f"{expire_time:016x}":
        raise RuntimeError("invalid activation code format")
    msg = f"QTA1:{parts[1]}".encode("ascii")
    expected = hmac.new(ACTIVATION_KEY, msg, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, parts[2]):
        raise RuntimeError("activation code tag mismatch")
    return expire_time


def cmd_probe(args):
    auth, usb, layout, serial_hash, tag = build_auth(args.disk)
    del auth
    print_summary(usb, layout, serial_hash, tag)
    return 0


def cmd_write(args):
    expire_time = parse_expire_time(args.expire_time)
    _auth, usb, layout, serial_hash, tag, outpath = write_auth(args.disk, args.output, expire_time)
    print_summary(usb, layout, serial_hash, tag, outpath)
    print(f"expire_time={expire_time}")
    return 0


def cmd_write_maint(args):
    expire_time = parse_expire_time(args.expire_time)
    tag, outpath = write_maint_auth(args.disk, args.output, expire_time)
    print(f"maint_auth_tag={tag.hex()}")
    print(f"auth_file={outpath}")
    print(f"expire_time={expire_time}")
    return 0


def verify_auth_file(auth_file, magic, key):
    data = pathlib.Path(auth_file).read_bytes()
    if len(data) != AUTH_STRUCT.size:
        return die(f"invalid auth size: {len(data)} != {AUTH_STRUCT.size}")
    fields = AUTH_STRUCT.unpack(data)
    if fields[0] != magic or fields[1] != AUTH_VERSION or fields[2] != AUTH_STRUCT.size:
        return die("invalid auth header")
    expected = hmac.new(key, data[:AUTH_TAG_OFFSET], hashlib.sha256).digest()
    if not hmac.compare_digest(expected, data[AUTH_TAG_OFFSET:]):
        return die("auth_tag mismatch")
    print("auth_tag=ok")
    print(f"expire_time={fields[9]}")
    return 0


def cmd_verify(args):
    return verify_auth_file(args.auth_file, AUTH_MAGIC, AUTH_KEY)


def cmd_verify_maint(args):
    return verify_auth_file(args.auth_file, MAINT_AUTH_MAGIC, MAINT_AUTH_KEY)


def cmd_verify_code(args):
    expire_time = verify_activation_code(args.activation_code)
    print(f"activation_code=ok")
    print(f"expire_time={expire_time}")
    return 0


def main(argv):
    parser = argparse.ArgumentParser(description="Qurtoy USB authorization helper")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("probe", help="print canonical USB/layout identity")
    p.add_argument("disk")
    p.set_defaults(func=cmd_probe)

    p = sub.add_parser("write", help="write qurtoy.auth to VTOYEFI or --output")
    p.add_argument("disk")
    p.add_argument("-o", "--output")
    p.add_argument("--expire-time", default="0")
    p.set_defaults(func=cmd_write)

    p = sub.add_parser("write-maint", help="write disk-independent maintenance auth to VTOYEFI or --output")
    p.add_argument("disk", nargs="?")
    p.add_argument("-o", "--output")
    p.add_argument("--expire-time", default="0")
    p.set_defaults(func=cmd_write_maint)

    p = sub.add_parser("verify", help="verify auth_tag for an auth file")
    p.add_argument("auth_file")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("verify-maint", help="verify auth_tag for a maintenance auth file")
    p.add_argument("auth_file")
    p.set_defaults(func=cmd_verify_maint)

    p = sub.add_parser("verify-code", help="verify a Windows Ventoy2Disk activation code")
    p.add_argument("activation_code")
    p.set_defaults(func=cmd_verify_code)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:
        return die(str(exc))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
