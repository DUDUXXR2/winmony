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
    images=raw['images'];allowed={'system','chip_prod','sys_prod','vendor','anco_hmos','cust','version'}
    for i,x in enumerate(images):
        name=x['name'];p=pathlib.Path(x['path']).resolve(strict=True)
        if name not in allowed or p.parent!=root.resolve() or p.name!=name+'.img' or p.stat().st_size!=x['bytes'] or ',' in str(p):raise RuntimeError('Unsafe image mapping')
        mode=x.get('filesystem')
        if mode not in ('erofs','ext4'):raise RuntimeError('Unrecognized filesystem')
        args+=['-drive',f'if=none,id=part{i},format=raw,readonly=on,file={p}','-device',f'virtio-blk-pci,drive=part{i}']
    args[args.index('-m')+1]='2048';env=os.environ.copy();env['PATH']=str(cfg.qemu/'bin')+os.pathsep+env.get('PATH','');env['TEMP']=str(cfg.temp);env['TMP']=str(cfg.temp)
    workflow.event('rootfs','in_progress','六个 PC 分区镜像SHA已验证，启动离线客体进行只读挂载')
    q=queue.Queue();proc=subprocess.Popen([exe]+args,cwd=cfg.lab,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    def reader():
        while True:
            b=os.read(proc.stdout.fileno(),4096)
            if not b:break
            q.put(b)
    threading.Thread(target=reader,daemon=True).start()
    deadline=time.monotonic()+330;log=workflow.STATE/'pc-services-console.log';prompt='localhost:~#';mount_ok=False;cli_ok=False;services_ok=False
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
            workflow.event('services','in_progress','已挂载六个用户态分区，准备隔离客体的临时根目录与运行时共享状态')
            rc,output=cmd('ln -s system/lib /tmp/hmroot/lib; ln -s system/bin /tmp/hmroot/bin; ln -s system/etc /tmp/hmroot/etc; ln -s system/usr /tmp/hmroot/usr; ln -s system/bin/init /tmp/hmroot/init; ln -s vendor /tmp/hmroot/chipset')
            if rc!=0:raise RuntimeError('temporary root aliases failed')
            rc,output=cmd('mkdir -p /tmp/run /tmp/hmroot/data/log/hilog /tmp/hmroot/data/log/dict /tmp/hmroot/dev/unix/socket /tmp/hmroot/dev/__parameters__ /tmp/hmroot/dev/memcg /tmp/hmroot/dev/cpuset /tmp/hmroot/dev/cpuctl /tmp/hmroot/log /tmp/hmroot/mnt/sandbox /tmp/hmroot/storage /tmp/hmroot/config /tmp/hmroot/tmp /tmp/hmroot/sys /tmp/hmroot/proc /tmp/hmroot/updater /tmp/hmroot/eng_system /tmp/hmroot/eng_chipset /tmp/hmroot/module_update')
            if rc!=0:raise RuntimeError('temporary data dirs failed')
            workflow.event('services','in_progress','启动公开 msh 共享状态守护进程；所有设备仅虚拟客体内部')
            rc,output=cmd('/mnt/msh -d /tmp/hmroot >/tmp/msh-daemon.log 2>&1 & sleep 1; test -s /tmp/run/arena')
            if rc!=0:raise RuntimeError('runtime daemon not ready')
            workflow.event('services','in_progress','共享状态已建立，尝试用户提供固件原始 init 第二阶段')
            rc,output=cmd('env PATH=/system/bin:/bin:/sbin /mnt/msh 1/tmp/hmroot /system/bin/init /bin/init --second-stage 0 >/tmp/init.log 2>&1 & echo INIT_PID=$!')
            if rc!=0:raise RuntimeError('init spawn failed')
            time.sleep(12)
            rc,output=cmd('ps | grep -E "init|hilogd|samgr|appspawn"; tail -n 18 /tmp/init.log; tail -n 18 /tmp/run/rt.log',40)
            print(output[-6000:],flush=True)
            services_ok=False
            workflow.event('services','in_progress','已完成原始 init 启动探测；查阅真实日志判断后续服务依赖，未宣称桌面启动')
            send('poweroff');proc.wait(timeout=20)
        except Exception as e:
            print('PC_FILESYSTEM_PROBE_BLOCKED',str(e),flush=True);workflow.event('services','blocked',f'系统服务探测：{str(e)[:250]}')
        finally:
            if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
    print('PC_READONLY_MOUNTS',mount_ok,'SERVICES_FULLY_VERIFIED',services_ok,flush=True)
    return 0 if mount_ok else 2
if __name__=='__main__':raise SystemExit(main())
