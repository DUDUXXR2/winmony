"""Execute the original loader smoke program in an isolated, read-only ARM64 Linux guest."""
from __future__ import annotations
import os, pathlib, queue, subprocess, threading, time, sys, re
BASE=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))
import workflow
from desktop import LocalConfig, ANSI
def main():
    cfg=LocalConfig();exe,args=cfg.command(mapped=True)
    env=os.environ.copy();env['PATH']=str(cfg.qemu/'bin')+os.pathsep+env.get('PATH','');env['TEMP']=str(cfg.temp);env['TMP']=str(cfg.temp)
    workflow.event('loader','in_progress','启动隔离 ARM64 Linux，映射独立只读测试目录')
    q=queue.Queue();p=subprocess.Popen([exe]+args,cwd=cfg.lab,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    def reader():
        while True:
            b=os.read(p.stdout.fileno(),4096)
            if not b:break
            q.put(b)
    threading.Thread(target=reader,daemon=True).start()
    text='';phase=0;passed=False;deadline=time.monotonic()+170;run_error=''
    workflow.STATE.mkdir(exist_ok=True);log=workflow.STATE/'loader-console.log'
    def send(cmd):
        for byte in (cmd+'\n').encode():
            p.stdin.write(bytes([byte]));p.stdin.flush();time.sleep(0.035)
    try:
        with log.open('wb') as out:
            while time.monotonic()<deadline:
                try:b=q.get(timeout=0.6)
                except queue.Empty:
                    if p.poll() is not None:break
                    continue
                out.write(b);out.flush();text=(text+ANSI.sub('',b.decode('utf-8','replace')).replace('\r',''))[-100000:]
                if phase==0 and 'localhost login:' in text:
                    workflow.event('loader','in_progress','Linux 客体已到登录提示，开始只读映射验证');send('root');text='';phase=1
                elif phase==1 and 'localhost:~#' in text:
                    send('mount -o ro /dev/vda1 /mnt');text='';phase=2
                elif phase==2 and 'localhost:~#' in text:
                    if 'mount:' in text:raise RuntimeError('测试目录挂载失败')
                    workflow.event('loader','in_progress','启动公开 msh 加载自制 ELF，等待真实输出与退出码')
                    send('/mnt/msh /mnt /hello hello; echo LOADER_RC=$?');text='';phase=3
                elif phase==3 and 'localhost:~#' in text:
                    passed=bool(re.search(r'WINMONY_LOADER_OK\s*\n',text) and re.search(r'LOADER_RC=0\s*\n',text))
                    if not passed:run_error=text[-1000:]
                    send('poweroff');text='';phase=4
                if phase==4 and p.poll() is not None:break
            if p.poll() is None:
                p.wait(timeout=8 if phase==4 else 1)
    except Exception as e:run_error=str(e)
    finally:
        if p.poll() is None:p.terminate();p.wait(timeout=10)
    if passed and p.returncode==0:
        workflow.event('loader','complete','原创 ELF 由 Droidmony msh 实际执行，输出 WINMONY_LOADER_OK，退出码0，客体正常关机')
        print('WINMONY_LOADER_REGRESSION_PASS',flush=True);return 0
    workflow.event('loader','failed','独立 ELF 加载未通过；详情见本地 loader-console.log')
    print('WINMONY_LOADER_REGRESSION_FAILED',run_error,flush=True);return 2
if __name__=='__main__':raise SystemExit(main())
