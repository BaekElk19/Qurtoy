#!/usr/bin/env python3
"""Run the Deepin initramfs hook in a fresh shell with disposable paths."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

HOOK = Path(__file__).resolve().parents[1] / 'IMG/cpio/ventoy/hook'


def check(mountroot):
    with TemporaryDirectory() as d:
        root = Path(d)
        ventoy = root / 'ventoy'
        (ventoy / 'hook').mkdir(parents=True)
        (root / 'proc').mkdir()
        (root / 'proc/cmdline').write_text('quiet live-media=/dev/sda1\n')
        init = root / 'init'
        init.write_text('mount -t proc proc /proc\nmountroot\n' if mountroot else '')
        service = root / 'lib/systemd/system/systemd-udevd.service'
        service.parent.mkdir(parents=True)
        service.write_text('SystemCallArchitectures=native\n')
        # Redirect the real rule writer and service editor into this fixture.
        lib = (HOOK / 'ventoy-os-lib.sh').read_text()
        assert lib.count('VT_RULE_DIR_PREFIX=""') == 1
        (ventoy / 'hook/ventoy-os-lib.sh').write_text(
            lib.replace('VT_RULE_DIR_PREFIX=""', f'VT_RULE_DIR_PREFIX="{root}"'))
        script = (HOOK / 'deepin/ventoy-hook.sh').read_text()
        for path in ('/ventoy/cmdline', '/proc/cmdline', '/init', '/scripts/casper'):
            script = script.replace(path, d + path)
        result = run(['/bin/sh'], input=script, text=True, capture_output=True,
                     env=dict(PATH='/usr/bin:/bin', VTOY_PATH=str(ventoy), CAT='cat',
                              SED='sed', GREP='grep', BUSYBOX_PATH='/bin', VTLOG=d+'/log'))
        assert not result.returncode and not result.stderr, result.stderr
        assert (ventoy / 'cmdline').read_text() == 'quiet live-media=/dev/mapper/ventoy\n'
        rules = root / 'etc/udev/rules.d/99-ventoy.rules'
        if mountroot:
            assert not rules.exists() and not service.read_text().startswith('#')
            assert 'disk_mount_hook.sh' in init.read_text().split('\nmountroot')[0]
            assert 'export LIVE_MEDIA=/dev/mapper/ventoy' in init.read_text()
        else:
            assert service.read_text().startswith('#SystemCallArchitectures')
            assert 'SUBSYSTEM=="block"' in rules.read_text()
            assert f'RUN+="{ventoy}/hook/deepin/udev_disk_hook.sh %k"' in rules.read_text()


if __name__ == '__main__':
    check(False)
    check(True)
    print('PASS Deepin udev and mountroot hooks in fresh shells')
