"""Read-only PC firmware filesystems and unmodified, harmless toybox CLI probe."""
from __future__ import annotations
import json, os, pathlib, queue, re, subprocess, threading, time, sys
BASE=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(BASE))
import workflow
from desktop import LocalConfig, ANSI
def main():
    cfg=LocalConfig();exe,args=cfg.command(mapped=True);root=cfg.lab/'winmony-data'/'pc'/'partitions'
    raw=json.loads((root/'verified-images.json').read_text(encoding='utf-8'));record=workflow.record('pc')
    if raw['source_sha256']!=record['sha256'] or raw['profile']!='pc':raise RuntimeError('Partition receipt mismatch')
    images=[x for x in raw['images'] if x['name']=='system'];allowed={'system','chip_prod','sys_prod','vendor','anco_hmos','cust','version'}
    for i,x in enumerate(images):
        name=x['name'];p=pathlib.Path(x['path']).resolve(strict=True)
        if name not in allowed or p.parent!=root.resolve() or p.name!=name+'.img' or p.stat().st_size!=x['bytes'] or ',' in str(p):raise RuntimeError('Unsafe image mapping')
        mode=x.get('filesystem')
        if mode not in ('erofs','ext4'):raise RuntimeError('Unrecognized filesystem')
        args+=['-drive',f'if=none,id=part{i},format=raw,readonly=on,file={p}','-device',f'virtio-blk-pci,drive=part{i}']
    env=os.environ.copy();env['PATH']=str(cfg.qemu/'bin')+os.pathsep+env.get('PATH','');env['TEMP']=str(cfg.temp);env['TMP']=str(cfg.temp)
    workflow.event('rootfs','in_progress','六个分区已全部挂载验证；针对 system 运行只读CLI路径适配回归')
    q=queue.Queue();proc=subprocess.Popen([exe]+args,cwd=cfg.lab,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    def reader():
        while True:
            b=os.read(proc.stdout.fileno(),4096)
            if not b:break
            q.put(b)
    threading.Thread(target=reader,daemon=True).start()
    deadline=time.monotonic()+220;log=workflow.STATE/'pc-cli-console.log';prompt='localhost:~#';mount_ok=False;cli_ok=False
    with log.open('wb') as out:
        def wait_for(marker,seconds=30):
            text='';end=min(deadline,time.monotonic()+seconds)
            while time.monotonic()<end:
                try:b=q.get(timeout=.5)
                except queue.Empty:
                    if proc.poll() is not None:break
                    continue
                out.write(b);out.flush();text=(text+ANSI.sub('',b.decode('utf-8','replace')).replace('\r',''))[-150000:]
                if marker in text:return text
            raise RuntimeError(f'Serial timeout waiting {marker}: {text[-700:]}')
        def send(cmd):
            for x in (cmd+'\n').encode():
                proc.stdin.write(bytes([x]));proc.stdin.flush();time.sleep(.035)
        def cmd(command,timeout=25):
            send(command+'; echo WINMONY_RC=$?');text=wait_for(prompt,timeout)
            rs=re.findall(r'WINMONY_RC=([0-9]+)\s*\n',text)
            if not rs:raise RuntimeError('No verified guest command exit: '+text[-400:])
            return int(rs[-1]),text
        try:
            wait_for('localhost login:',90);send('root');wait_for(prompt)
            rc,_=cmd('mount -o ro /dev/vda1 /mnt');assert rc==0,'test folder mount failed'
            rc,_=cmd('mkdir -p /tmp/parts /tmp/hmroot');assert rc==0
            # All attached images come from this host's verified receipt, and are read-only.
            for i,x in enumerate(images):
                name=x['name'];dev='/dev/vd'+chr(ord('b')+i);part='/tmp/parts/'+name
                rc,_=cmd('mkdir -p '+part);assert rc==0
                opts='ro,noload' if x['filesystem']=='ext4' else 'ro'
                rc,output=cmd(f"mount -t {x['filesystem']} -o {opts} {dev} {part}",40)
                if rc!=0:raise RuntimeError(name+' mount failed: '+output[-450:])
                rc,_=cmd(f'mkdir -p /tmp/hmroot/{name}');assert rc==0
                rc,output=cmd(f'if [ -d {part}/{name} ]; then mount --bind {part}/{name} /tmp/hmroot/{name}; else mount --bind {part} /tmp/hmroot/{name}; fi')
                if rc!=0:raise RuntimeError(name+' bind failed: '+output[-450:])
                workflow.event('rootfs','in_progress',f'{name} 文件系统已在 ARM64 客体只读挂载')
            mount_ok=True
            rc,_=cmd('ln -s system/lib /tmp/hmroot/lib; ln -s system/bin /tmp/hmroot/bin; ln -s system/etc /tmp/hmroot/etc');assert rc==0
            rc,output=cmd('ls -l /tmp/hmroot/system/bin/toybox /tmp/hmroot/system/lib/ld-musl-aarch64.so.1')
            if rc!=0:raise RuntimeError('Expected public CLI path missing: '+output[-500:])
            workflow.event('rootfs','in_progress','已配置临时客体标准路径别名，不改变固件；重试未修改 toybox 帮助')
            rc,output=cmd('/mnt/msh /tmp/hmroot /system/bin/toybox toybox --help',40)
            print(output[-1600:],flush=True)
            cli_ok=rc==0 and 'toybox' in output.lower()
            if cli_ok:workflow.event('rootfs','in_progress','真实固件 toybox --help 通过运行时执行，仍待启动服务与图形适配')
            else:workflow.event('rootfs','in_progress','文件系统挂载成功，但真实系统 CLI 尚未执行通过；错误见处理日志文件')
            send('poweroff');proc.wait(timeout=20)
        except Exception as e:
            print('PC_FILESYSTEM_PROBE_BLOCKED',str(e),flush=True);workflow.event('rootfs','blocked',f'客体挂载/CLI 验证：{str(e)[:250]}')
        finally:
            if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
    print('PC_READONLY_MOUNTS',mount_ok,'PC_REAL_CLI',cli_ok,flush=True)
    return 0 if mount_ok and cli_ok else 2
if __name__=='__main__':raise SystemExit(main())
