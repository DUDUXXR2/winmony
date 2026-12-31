"""Execute the original loader smoke program in an isolated, read-only ARM64 Linux guest."""
from __future__ import annotations
import os, pathlib, queue, subprocess, threading, time, sys, re
BASE=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))
import workflow
from desktop import LocalConfig, ANSI
def main():
    cfg=LocalConfig();exe,args=cfg.command(mapped=False)
    args[args.index('-smp')+1]='4';args[args.index('-m')+1]='1536'
    args[args.index('-display')+1]='egl-headless';args+=['-device','virtio-gpu-gl-pci']
    env=os.environ.copy();env['PATH']=str(cfg.qemu/'bin')+os.pathsep+env.get('PATH','');env['TEMP']=str(cfg.temp);env['TMP']=str(cfg.temp)
    q=queue.Queue();p=subprocess.Popen([exe]+args,cwd=cfg.lab,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    def reader():
        while True:
            b=os.read(p.stdout.fileno(),4096)
            if not b:break
            q.put(b)
    threading.Thread(target=reader,daemon=True).start()
    text='';phase=0;passed=False;deadline=time.monotonic()+200;run_error='';evidence=''
    log=workflow.STATE/'gpu-console.log'
    def send(cmd):
        for byte in (cmd+'\n').encode():
            p.stdin.write(bytes([byte]));p.stdin.flush();time.sleep(0.035)
    try:
        with log.open('wb') as out:
            while time.monotonic()<deadline:
                try:b=q.get(timeout=.6)
                except queue.Empty:
                    if p.poll() is not None:break
                    continue
                out.write(b);out.flush();text=(text+ANSI.sub('',b.decode('utf-8','replace')).replace('\r',''))[-100000:]
                if phase==0 and 'localhost login:' in text:send('root');text='';phase=1
                elif phase==1 and 'localhost:~#' in text:
                    send('modprobe virtio_gpu; ls -l /dev/dri; dmesg | grep -iE "virtio_gpu|virgl|drm" | tail -n 20; test -c /dev/dri/renderD128; echo GPU_DRM_RC=$?');text='';phase=2
                elif phase==2 and 'localhost:~#' in text:
                    evidence=text;passed=bool(re.search(r'GPU_DRM_RC=0\s*\n',text));send('poweroff');phase=3;text=''
                if phase==3 and p.poll() is not None:break
            if p.poll() is None:p.wait(timeout=10 if phase==3 else 1)
    except Exception as e:run_error=str(e)
    finally:
        if p.poll() is None:p.terminate();p.wait(timeout=10)
    print('VIRTIO_DRM_RENDER_NODE',passed,'QEMU_EXIT',p.returncode,'NOTE: this is not a verified Intel GPU rendering benchmark',flush=True)
    print(evidence[-5500:],run_error,flush=True)
    workflow.event('graphics','in_progress',f'Linux virtio DRM render node={passed}; actual Harmony compositor and host GPU rendering not yet verified')
    return 0 if passed else 2
if __name__=='__main__':raise SystemExit(main())
