"""Prepare only the new blank PC virtual data disk using trusted offline Alpine ISO."""
import hashlib,json,os,pathlib,queue,re,subprocess,sys,threading,time
BASE=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(BASE))
sys.stdout.reconfigure(errors="replace")
import workflow
from desktop import LocalConfig,ANSI
cfg=LocalConfig();exe,args=cfg.command(mapped=False)
data=(cfg.lab/'winmony-data'/'pc'/'winmony-desktop-data.qcow2').resolve(strict=True)
assert data.name=='winmony-desktop-data.qcow2' and data.parent==(cfg.lab/'winmony-data'/'pc').resolve()
env={**os.environ,'PATH':str(cfg.qemu/'bin')+os.pathsep+os.environ.get('PATH',''),'TEMP':str(cfg.temp),'TMP':str(cfg.temp)}
info=json.loads(subprocess.check_output([str(cfg.qemu/'bin'/'qemu-img.exe'),'info','--output=json',str(data)],env=env,text=True))
assert info['format']=='qcow2' and info['virtual-size']==16*1024**3 and info['actual-size']==197120 and not info.get('backing-filename'), 'Not the exact new blank disk'
direct=cfg.lab/'images'/'alpine-direct-boot'
for n,h in [('vmlinuz-virt','76c75d9e2f489ff3616ab70108891d4a5966e5dd96065a4bd17f0738c213e85a'),('initramfs-virt','ffaef9a2cdd0bb32a5605a79e7fdf4135f5b86c298eb0fd85ceb72498620e7c5')]:
 assert hashlib.sha256((direct/n).read_bytes()).hexdigest()==h
for flag in ('-bios','-boot'):
 i=args.index(flag);del args[i:i+2]
args[args.index('-cpu')+1]='cortex-a76';args[args.index('-smp')+1]='1';args[args.index('-m')+1]='384';args[args.index('-accel')+1]='tcg,thread=multi,tb-size=64'
args+=['-kernel',str(direct/'vmlinuz-virt'),'-initrd',str(direct/'initramfs-virt'),'-append','modules=loop,squashfs,sd-mod,usb-storage quiet console=tty0 console=ttyAMA0','-drive',f'if=none,id=data,format=qcow2,file={data}','-device','virtio-blk-pci,drive=data,serial=WINMONYDATA']
proc=subprocess.Popen([exe]+args,cwd=cfg.lab,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));q=queue.Queue()
def reader():
 while True:
  b=os.read(proc.stdout.fileno(),4096)
  if not b:break
  q.put(b)
threading.Thread(target=reader,daemon=True).start()
with (workflow.STATE/'prepare-pc-data-disk-console.log').open('wb') as out:
 def wait(marker,timeout=60):
  end=time.monotonic()+timeout;s=''
  while time.monotonic()<end:
   try:b=q.get(timeout=.5)
   except queue.Empty:
    if proc.poll() is not None:break
    continue
   out.write(b);out.flush();s=(s+ANSI.sub('',b.decode('utf-8','replace')).replace('\r',''))[-50000:]
   if marker in s:return s
  raise RuntimeError('Guest wait timeout '+s[-500:])
 def send(c):
  for b in (c+'\n').encode():proc.stdin.write(bytes([b]));proc.stdin.flush();time.sleep(.02)
 def cmd(c,timeout=60):
  send(c+'; echo WINMONY_RC=$?');s=wait('localhost:~#',timeout);print(s[-2500:])
  r=re.findall(r'WINMONY_RC=(\d+)\s*\n',s)
  if not r or int(r[-1]):raise RuntimeError('Guest command failed')
 try:
  wait('localhost login:',120);send('root');wait('localhost:~#')
  cmd('test -b /dev/vda && test "$(cat /sys/block/vda/serial 2>/dev/null || cat /sys/block/vda/device/serial 2>/dev/null)" = WINMONYDATA && test "$(cat /sys/block/vda/size)" = 33554432 && echo WINMONY_ONLY_NEW_VIRTUAL_DISK_VERIFIED')
  cmd('mkdir -p /tmp/winiso && mount -t iso9660 -o ro /dev/sr0 /tmp/winiso && test -f /tmp/winiso/apks/aarch64/APKINDEX.tar.gz')
  cmd('apk add --no-network --repository /tmp/winiso/apks e2fsprogs',120)
  cmd('test -x /sbin/mkfs.ext4 && mkfs.ext4 -F -L WINMONYDATA /dev/vda',120)
  cmd('mkdir -p /tmp/data && mount -t ext4 -o rw,noatime /dev/vda /tmp/data && echo Winmony-ordinary-PC-data-v1 > /tmp/data/.winmony-data-volume && sync && df -m /tmp/data && umount /tmp/data && blkid /dev/vda',60)
  print('WINMONY_PERSISTENT_DATA_DISK_PREPARED',flush=True)
  send('poweroff')
  try:proc.wait(timeout=20)
  except subprocess.TimeoutExpired:pass
 finally:
  if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
