"""Prepare only the new blank PC virtual data disk using trusted offline Alpine ISO."""
import hashlib,json,os,pathlib,queue,re,subprocess,sys,threading,time
BASE=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(BASE))
sys.stdout.reconfigure(errors="replace")
import workflow
from desktop import LocalConfig,ANSI
cfg=LocalConfig();exe,args=cfg.command(mapped=False)
root=cfg.lab/'winmony-data'/'pc'/'partitions'
records=json.loads((root/'verified-images.json').read_text(encoding='utf-8'))
x=next(x for x in records['images'] if x['name']=='system')
data=pathlib.Path(x['path']).resolve(strict=True)
assert data.name=='system.img' and data.parent==root.resolve() and data.stat().st_size==x['bytes']
env={**os.environ,'PATH':str(cfg.qemu/'bin')+os.pathsep+os.environ.get('PATH',''),'TEMP':str(cfg.temp),'TMP':str(cfg.temp)}
direct=cfg.lab/'images'/'alpine-direct-boot'
for n,h in [('vmlinuz-virt','76c75d9e2f489ff3616ab70108891d4a5966e5dd96065a4bd17f0738c213e85a'),('initramfs-virt','ffaef9a2cdd0bb32a5605a79e7fdf4135f5b86c298eb0fd85ceb72498620e7c5')]:
 assert hashlib.sha256((direct/n).read_bytes()).hexdigest()==h
for flag in ('-bios','-boot'):
 i=args.index(flag);del args[i:i+2]
args[args.index('-cpu')+1]='cortex-a76';args[args.index('-smp')+1]='1';args[args.index('-m')+1]='384';args[args.index('-accel')+1]='tcg,thread=multi,tb-size=64'
args+=['-kernel',str(direct/'vmlinuz-virt'),'-initrd',str(direct/'initramfs-virt'),'-append','modules=loop,squashfs,sd-mod,usb-storage quiet console=tty0 console=ttyAMA0','-drive',f'if=none,id=data,format=raw,readonly=on,file={data}','-device','virtio-blk-pci,drive=data,serial=WINMONYACCOUNTRO']
proc=subprocess.Popen([exe]+args,cwd=cfg.lab,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));q=queue.Queue()
def reader():
 while True:
  b=os.read(proc.stdout.fileno(),4096)
  if not b:break
  q.put(b)
threading.Thread(target=reader,daemon=True).start()
with (workflow.STATE/'inspect-huks-config-console.log').open('wb') as out:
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
  cmd('test -b /dev/vda && test "$(cat /sys/block/vda/serial 2>/dev/null || cat /sys/block/vda/device/serial 2>/dev/null)" = WINMONYACCOUNTRO && test "$(cat /sys/block/vda/ro)" = 1')
  cmd('mkdir -p /tmp/part && mount -t '+x['filesystem']+' -o '+('ro,noload' if x['filesystem']=='ext4' else 'ro')+' /dev/vda /tmp/part')
  cmd('if [ -d /tmp/part/system/etc/init ]; then root=/tmp/part/system; else root=/tmp/part; fi; echo WINMONY_HUKS_CONFIG_FILES; ls "$root/etc/init" | grep -iE "huks|hks|key|storage|useriam"; echo WINMONY_HUKS_FILES; ls "$root/bin" | grep -iE "huks|hks"; ls "$root/lib64" | grep -iE "huks|hks"; ls "$root/profile" | grep -iE "huks|hks|storage"; for f in "$root"/etc/init/*huks*.cfg "$root"/etc/init/*hks*.cfg "$root"/profile/*huks*.json "$root"/profile/*hks*.json; do if [ -f "$f" ]; then echo FILE=$f; cat "$f"; fi; done',60)
  cmd('if [ -d /tmp/part/system/etc/init ]; then root=/tmp/part/system; else root=/tmp/part; fi; echo WINMONY_ACCOUNT_DATA_CONFIG; cat "$root/etc/account/os_account_config.json" "$root/etc/param/account.para"; echo WINMONY_HUKS_TRIGGER; grep -l -iE "huksService|huks_service|huks" "$root"/etc/init/*.cfg | head -n 30',60)
  print('WINMONY_HUKS_CONFIGURATION_READ',flush=True)
  send('poweroff')
  try:proc.wait(timeout=20)
  except subprocess.TimeoutExpired:pass
 finally:
  if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
