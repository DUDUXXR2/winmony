"""Save a live Winmony overlay as a private, crash-consistent local PC disk."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from local_config import LocalConfig


def request(stream, name, **args):
    stream.write((json.dumps(dict(execute=name, arguments=args, id=name)) + '\r\n').encode())
    stream.flush()
    while True:
        line = stream.readline()
        if not line:
            raise ConnectionError('Guest QMP closed')
        reply = json.loads(line)
        if reply.get('id') == name:
            if 'error' in reply:
                raise RuntimeError(reply['error'])
            return reply['return']


def main():
    cfg = LocalConfig()
    session = json.loads((ROOT/'.local-state/live-guest-session.json').read_text(encoding='utf-8'))
    run = session['run']
    if not (session['active'] and session.get('trace_bms') and len(run) == 19 and run.isdecimal()):
        raise RuntimeError('Expected an active temporary BMS session')
    pc = cfg.lab/'winmony-data'/'pc'
    final = pc / ('bms-' + run + time.strftime('-%Y%m%d-%H%M%S.qcow2'))
    dest = final.with_suffix('.partial')
    if final.exists():
        raise FileExistsError(final)
    img = str(cfg.qemu/'bin'/'qemu-img.exe')
    env = dict(os.environ, TEMP=str(cfg.temp), TMP=str(cfg.temp))
    with socket.create_connection(('127.0.0.1', session['qmp_port']), timeout=90) as conn:
        with conn.makefile('rwb') as stream:
            if 'QMP' not in json.loads(stream.readline()):
                raise ValueError('Missing QMP greeting')
            def call(name, **args):
                return request(stream, name, **args)
            call('qmp_capabilities')
            if call('query-name').get('name') != 'HarmonyOS PC1 - actual guest':
                raise RuntimeError('Unexpected guest')
            disk = next(b['inserted'] for b in call('query-block') if b['device'] == 'winmonydata')
            if (disk['drv'] != 'qcow2' or disk['image']['virtual-size'] != 16*1024**3 or
                    disk.get('backing_file_depth') != 1):
                raise RuntimeError('Expected a temporary 16 GiB PC data disk')
            node = 'wm_copy_' + str(time.time_ns())
            job = node + '_job'
            # Reserve a new file exclusively and never attach the copy as guest storage.
            dest.touch(exist_ok=False)
            subprocess.run([img, 'create', '-q', '-f', 'qcow2', str(dest), '16G'], env=env, check=True)
            call('blockdev-add', driver='qcow2', file={'driver':'file', 'filename':dest.as_posix()},
                 **{'node-name':node})
            active = False
            try:
                call('blockdev-backup', device=disk['node-name'], target=node, sync='full',
                     **{'job-id':job, 'auto-dismiss':False})
                active = True
                while True:
                    status = next(j for j in call('query-jobs') if j['id'] == job)
                    if status['status'] == 'concluded':
                        active = False
                        call('job-dismiss', id=job)
                        if 'error' in status or status['current-progress'] != status['total-progress']:
                            raise RuntimeError('Backup failed. Do not boot the incomplete copy.')
                        break
                    time.sleep(1)
            finally:
                if not active:
                    call('blockdev-del', **{'node-name':node})
    subprocess.run([img, 'check', '-q', str(dest)], env=env, check=True)
    dest.rename(final)
    print('PC_CHECKPOINT', final.name, 'QCOW2_OK', 'EXT4_REPLAY_REQUIRED')


if __name__ == '__main__':
    main()
