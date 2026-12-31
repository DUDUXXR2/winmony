"""Verify real pixels from an isolated Linux guest framebuffer. Never treat this as Harmony rendering."""
from __future__ import annotations
import argparse,json,os,pathlib,queue,re,socket,subprocess,sys,threading,time
BASE=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(BASE))
from desktop import LocalConfig,ANSI
import workflow

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--software',action='store_true');opt=ap.parse_args()
    cfg=LocalConfig();exe,args=cfg.command(mapped=True)
    args[args.index('-smp')+1]='4';args[args.index('-m')+1]='1536'
    mode='software' if opt.software else 'virgl';args[args.index('-display')+1]='none' if opt.software else 'egl-headless';args+=['-device','virtio-gpu-pci' if opt.software else 'virtio-gpu-gl-pci']
    # Dedicated read-only test folder; no real data or physical disks are attached.
    pattern=cfg.lab/'runtime-probe'/'frame-test.bin';pattern.write_bytes(bytes((0x11,0x77,0xdd,0xff))*4*1024*1024)
    with socket.socket() as reserved:reserved.bind(('127.0.0.1',0));port=reserved.getsockname()[1]
    args+=['-qmp',f'tcp:127.0.0.1:{port},server=on,wait=off']
    env=os.environ.copy();env['PATH']=str(cfg.qemu/'bin')+os.pathsep+env.get('PATH','');env['TEMP']=str(cfg.temp);env['TMP']=str(cfg.temp)
    p=subprocess.Popen([exe]+args,cwd=cfg.lab,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));q=queue.Queue();log=workflow.STATE/f'framebuffer-{mode}.log'
    def reader():
        while True:
            b=os.read(p.stdout.fileno(),4096)
            if not b:break
            q.put(b)
    threading.Thread(target=reader,daemon=True).start(); deadline=time.monotonic()+210;prompt='localhost:~#';conn=None;passed=False;reason=''
    def send(cmd):
        for x in (cmd+'\n').encode():p.stdin.write(bytes([x]));p.stdin.flush();time.sleep(.035)
    with log.open('wb') as out:
        def wait(marker,seconds=40):
            text='';end=min(deadline,time.monotonic()+seconds)
            while time.monotonic()<end:
                try:b=q.get(timeout=.5)
                except queue.Empty:
                    if p.poll() is not None:break
                    continue
                out.write(b);out.flush();text=(text+ANSI.sub('',b.decode('utf-8','replace')).replace('\r',''))[-100000:]
                if marker in text:return text
            raise RuntimeError('Serial wait failed '+marker+' '+text[-500:])
        def cmd(line,seconds=35):
            send(line+'; echo FRAME_RC=$?');text=wait(prompt,seconds)
            m=re.findall(r'FRAME_RC=(\d+)\s*\n',text)
            if not m or int(m[-1])!=0:raise RuntimeError('Guest command failed '+text[-700:])
            return text
        def qmp(f,command,arguments=None):
            obj={'execute':command,'id':'probe'}
            if arguments is not None:obj['arguments']=arguments
            f.write((json.dumps(obj)+'\r\n').encode());f.flush()
            while True:
                line=f.readline()
                if not line:raise RuntimeError('QMP closed')
                msg=json.loads(line)
                if msg.get('id')=='probe':
                    if 'error' in msg:raise RuntimeError('QMP '+str(msg['error']))
                    return msg.get('return')
        def capture(f,name):
            pic=workflow.STATE/f'framebuffer-{mode}-{name}.ppm'
            qmp(f,'screendump',{'filename':str(pic).replace('\\','/')})
            raw=pic.read_bytes();m=re.match(br'P6\s+(\d+)\s+(\d+)\s+255\s',raw)
            if not m:raise RuntimeError('Invalid PPM screenshot')
            w,h=map(int,m.groups());pixels=raw[m.end():]
            if len(pixels)!=w*h*3:raise RuntimeError('PPM size mismatch')
            matched=sum(pixels[i:i+3]==b'\xdd\x77\x11' for i in range(0,len(pixels),3))
            return w,h,matched
        try:
            for _ in range(50):
                try:conn=socket.create_connection(('127.0.0.1',port),timeout=.25);break
                except OSError:
                    if p.poll() is not None:raise RuntimeError('QEMU exited during launch')
                    time.sleep(.1)
            if conn is None:raise RuntimeError('Local QMP not available')
            conn.settimeout(20);f=conn.makefile('rwb');g=json.loads(f.readline());assert 'QMP' in g;qmp(f,'qmp_capabilities')
            wait('localhost login:',100);send('root');wait(prompt)
            cmd('mount -o ro /dev/vda1 /mnt; modprobe virtio_gpu; test -c /dev/fb0')
            config=cmd('cat /sys/class/graphics/fb0/virtual_size /sys/class/graphics/fb0/bits_per_pixel; cat /sys/class/graphics/fb0/stride || true');print(config[-1000:],flush=True)
            before=capture(f,'before')
            # Only the guest framebuffer is written. The synthetic source is read-only.
            output=cmd('w=$(cut -d, -f1 /sys/class/graphics/fb0/virtual_size); h=$(cut -d, -f2 /sys/class/graphics/fb0/virtual_size); b=$(cat /sys/class/graphics/fb0/bits_per_pixel); s=$(cat /sys/class/graphics/fb0/stride 2>/dev/null || echo $((w*b/8))); test "$b" = 32 && test $((s*h)) -le 16777216 && dd if=/mnt/frame-test.bin of=/dev/fb0 bs=$s count=$h 2>/tmp/frame-dd.log');print(output[-1000:],flush=True)
            time.sleep(1);after=capture(f,'after');passed=after[2]>max(1000,after[0]*after[1]//10) and after[2]>before[2]+1000
            print('FRAMEBUFFER_EVIDENCE',mode,'before=',before,'after=',after,'PASS=',passed,flush=True)
            send('poweroff');p.wait(timeout=20)
        except Exception as e:reason=str(e);print('FRAMEBUFFER_PROBE_BLOCKED',reason,flush=True)
        finally:
            if conn:conn.close()
            if p.poll() is None:p.terminate();p.wait(timeout=10)
    workflow.event('graphics','in_progress',f'Linux guest framebuffer {mode} pixel test={passed}; Harmony desktop rendering still unverified. {reason[:120]}')
    return 0 if passed and p.returncode==0 else 2
if __name__=='__main__':raise SystemExit(main())
