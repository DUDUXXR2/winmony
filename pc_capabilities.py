"""Check the installed ARM64 emulator against the PC guest's actual launch flags."""
import json
import os
from pathlib import Path
import platform
import re
import subprocess


def inspect_capabilities(exe, query=None):
    exe = Path(exe)
    def read_help(flag):
        if query:
            return query(flag)
        result = subprocess.run(
            [str(exe), flag, 'help'], timeout=15, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            errors='replace', env={**os.environ, 'PATH': str(exe.parent) + os.pathsep + os.environ.get('PATH', '')},
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if result.returncode:
            raise RuntimeError(f'{flag} help exited {result.returncode}')
        return result.stdout

    def names(flag):
        return set(re.findall(r'(?m)^[ \t]*([a-z0-9_-]+)[ \t]*\r?$', read_help(flag)))

    engines = names('-accel')
    machines = set(re.findall(r'(?m)^([\w.-]+)\s', read_help('-machine')))
    devices = set(re.findall(r'(?m)^name "([^"]+)"', read_help('-device')))
    cpus = set(re.findall(r'(?m)^[ \t]*([\w.-]+)', read_help('-cpu')))
    displays = names('-display')
    checks = {'accel:tcg': 'tcg' in engines, 'machine:virt': 'virt' in machines,
              'cpu:cortex-a76': 'cortex-a76' in cpus, 'display:sdl': 'sdl' in displays}
    for name in ('virtio-gpu-pci', 'virtio-blk-pci', 'virtio-scsi-pci', 'scsi-cd',
                 'virtio-keyboard-pci', 'virtio-mouse-pci'):
        checks['device:' + name] = name in devices
    return {'host_arch': platform.machine(), 'target_arch': 'aarch64',
            'accelerators': sorted(engines), 'requested': 'tcg',
            'missing': [name for name, ok in checks.items() if not ok]}


def require_pc(exe):
    report = inspect_capabilities(exe)
    print('WINMONY_PC_CAPABILITIES', json.dumps(report), flush=True)
    if report['missing']:
        raise RuntimeError('Missing QEMU PC guest features: ' + ', '.join(report['missing']))
    return report


if __name__ == '__main__':
    from local_config import LocalConfig
    require_pc(LocalConfig().executable())
