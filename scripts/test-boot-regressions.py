#!/usr/bin/env python3
"""Mandatory local regression suite for a Windows candidate, before its final rename."""
import lzma
import os
from pathlib import Path
import runpy
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TESTS = ('deepin-hook', 'efi-drivers', 'fat-iso-map', 'exfat-iso-map',
         'loongarch-loader', 'loongarch-map', 'mips-relocator', 'mips-maps')


def decoder_controls():
    check = runpy.run_path(str(ROOT/'scripts/check-runtime.py'))
    cpio = (ROOT/'INSTALL/ventoy/ventoy_loongarch64.cpio').read_bytes()
    tools = check['unpack'](lzma.decompress(check['unpack'](cpio)['ventoy/tool.cpio.xz'][1]))
    key = 'tool/lz4cat'
    mode, binary = tools[key]
    # Same ELF class and byte order, but AArch64 instead of LoongArch.
    wrong = binary[:18] + (183).to_bytes(2, 'little') + binary[20:]
    for reason, value in [('missing', None), ('arm64', (mode, wrong)),
                          ('not executable', (mode & ~0o111, binary))]:
        trial = tools.copy()
        del trial[key]
        if value:
            trial[key] = value
        try:
            check['check_loongarch'](cpio, trial, False)
        except ValueError as exc:
            if 'lz4cat' not in str(exc):
                raise
        else:
            raise RuntimeError('accepted invalid lz4cat: ' + reason)
        print('PASS rejected lz4cat', reason, flush=True)


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit('usage: test-boot-regressions.py candidate.zip [materials-directory]')
    if not __debug__ or os.environ.get('PYTHONOPTIMIZE'):
        sys.exit('Boot tests require enabled Python assertions')
    candidate = Path(sys.argv[1]).resolve()
    if candidate.suffix != '.zip':
        sys.exit('Expected a Windows candidate ZIP')
    materials = Path(sys.argv[2]).resolve() if len(sys.argv) == 3 else ROOT/'INSTALL'

    def run(*args):
        print('RUN', *args, flush=True)
        subprocess.run(args, cwd=ROOT, check=True)

    run(sys.executable, 'scripts/check-runtime.py', candidate, materials)
    run(sys.executable, 'scripts/check-runtime.py', '--probe')
    decoder_controls()
    for test in TESTS:
        run(sys.executable, f'scripts/test-{test}.py')
    run('grub-script-check', 'INSTALL/grub/grub.cfg')
    print('PASS candidate boot regressions', candidate)


if __name__ == '__main__':
    main()
