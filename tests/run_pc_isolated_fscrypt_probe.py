"""Real fscrypt test using only a newly created isolated QCOW2, verified Alpine and signed APK."""
from __future__ import annotations
import argparse, codecs, hashlib, json, os, pathlib, queue, re, shutil, subprocess, sys, threading, time, uuid
from serial_receipt import tagged_command, completed_receipt

ISO="alpine-virt-3.25.1-aarch64.iso"
SHA={
 ISO:"cf1d3e11b10a910f56c09f5c72209f895ad568cc1bf05518958c3d1675bd4ebd",
 "vmlinuz-virt":"76c75d9e2f489ff3616ab70108891d4a5966e5dd96065a4bd17f0738c213e85a",
 "initramfs-virt":"ffaef9a2cdd0bb32a5605a79e7fdf4135f5b86c298eb0fd85ceb72498620e7c5"}
GUEST=r'''#!/bin/sh
set -eu
set -o pipefail
dev=
for b in /sys/block/vd*; do
 serial=$(cat "$b/serial" 2>/dev/null || cat "$b/device/serial" 2>/dev/null || true)
 if [ "$serial" = WINMONYDATA ]; then
  test -z "$dev"
  dev=/dev/$(basename "$b")
  test "$(cat "$b/size")" = 33554432
 fi
done
test -n "$dev"
test -b "$dev"
test -z "$(awk -v d="$dev" '$1==d {print $0}' /proc/mounts)"
# BusyBox blkid may return 0 on a blank device. Inspect the actual signature
# output rather than equating its exit code with the presence of a filesystem.
blkid_rc=0
blkid "$dev" >/tmp/old-blkid 2>/tmp/old-blkid.err || blkid_rc=$?
echo "WINMONY_BLKID_RC=$blkid_rc"
signature=$(cat /tmp/old-blkid)
printf 'WINMONY_BLKID_OUTPUT=%s\n' "$signature"
test ! -s /tmp/old-blkid.err
case "$signature" in ""|"$dev:") ;; *) echo WINMONY_REFUSE_EXISTING_FILESYSTEM; exit 11;; esac
echo "WINMONY_NEW_DATA_DISK_VERIFIED=$dev"
# ext4 may be modular in the Alpine direct-boot guest. Load it before
# checking the actual kernel's published feature set.
modprobe ext4
echo WINMONY_KERNEL_EXT4_FEATURES
cat /proc/filesystems
ls -l /sys/fs/ext4/features
test -e /sys/fs/ext4/features/encryption
cat /sys/fs/ext4/features/encryption
mkdir -p /tmp/winiso /tmp/wmdata
mount -t iso9660 -o ro /dev/sr0 /tmp/winiso
test -f /tmp/winiso/apks/aarch64/APKINDEX.tar.gz
# Alpine must verify package signatures; never use --allow-untrusted.
test -f /mnt/community/aarch64/APKINDEX.tar.gz
test -f /mnt/community/aarch64/fscryptctl-1.3.0-r0.apk
: > /tmp/winmony-repositories
apk add --no-network --repositories-file /tmp/winmony-repositories --repository /tmp/winiso/apks --repository /mnt/community e2fsprogs fscryptctl=1.3.0-r0
command -v mkfs.ext4
command -v fscryptctl
mkfs.ext4 -F -O encrypt -L WINMONYDATA "$dev"
feature=$(od -An -tu4 -j1120 -N4 "$dev")
test $((feature & 65536)) -ne 0
echo "WINMONY_EXT4_ENCRYPT_FEATURE=$feature"
mount -t ext4 -o rw,noatime "$dev" /tmp/wmdata
test "$(awk '$2=="/tmp/wmdata" {print $1}' /proc/mounts)" = "$dev"
umask 077
key=/tmp/winmony-fscrypt-test-key
plain=/tmp/winmony-fscrypt-plain
trap 'rm -f "$key" "$plain"' EXIT
dd if=/dev/urandom of="$key" bs=64 count=1 2>/dev/null
dd if=/dev/urandom of="$plain" bs=4096 count=1 2>/dev/null
identifier=$(fscryptctl add_key /tmp/wmdata < "$key")
test "$(printf '%s' "$identifier" | wc -c)" -eq 32
mkdir /tmp/wmdata/encrypted-test
fscryptctl set_policy "$identifier" /tmp/wmdata/encrypted-test
fscryptctl get_policy /tmp/wmdata/encrypted-test
echo WINMONY_FSCRYPT_POLICY_SET
cp "$plain" /tmp/wmdata/encrypted-test/payload.bin
sync
cmp -s "$plain" /tmp/wmdata/encrypted-test/payload.bin
echo WINMONY_FSCRYPT_WRITE_READ_VERIFIED
fscryptctl remove_key "$identifier" /tmp/wmdata
sync
umount /tmp/wmdata
mount -t ext4 -o rw,noatime "$dev" /tmp/wmdata
if cat /tmp/wmdata/encrypted-test/payload.bin >/dev/null 2>&1; then echo WINMONY_FSCRYPT_LOCK_FAILED; exit 12; fi
echo WINMONY_FSCRYPT_LOCKED_READ_DENIED
restored=$(fscryptctl add_key /tmp/wmdata < "$key")
test "$restored" = "$identifier"
cmp -s "$plain" /tmp/wmdata/encrypted-test/payload.bin
echo WINMONY_FSCRYPT_UNLOCK_READ_VERIFIED
rm /tmp/wmdata/encrypted-test/payload.bin
rmdir /tmp/wmdata/encrypted-test
fscryptctl remove_key "$identifier" /tmp/wmdata
rm -f "$key" "$plain"
printf '%s\n' 'Winmony-ordinary-PC-data-v1' > /tmp/wmdata/.winmony-data-volume
printf '%s\n' 'Verified fscrypt policy, write/read, lock denial and unlock/read in isolated Alpine guest.' > /tmp/wmdata/.winmony-fscrypt-verified
sync
umount /tmp/wmdata
e2fsck -fn "$dev"
umount /tmp/winiso
echo WINMONY_FSCRYPT_TEST_PASS
'''

def verified(p):
 p=p.resolve(strict=True)
 with p.open("rb") as f:
  if hashlib.file_digest(f,"sha256").hexdigest()!=SHA[p.name]: raise RuntimeError(f"Hash mismatch: {p.name}")
 return p

def main():
 sys.stdout.reconfigure(errors="backslashreplace")
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument("--lab",type=pathlib.Path,required=True)
 ap.add_argument("--qemu",type=pathlib.Path,required=True)
 ap.add_argument("--v1-probe",type=pathlib.Path,help="Explicit verified static ARM64 probe for an additional v1 policy test on the new disk")
 a=ap.parse_args()
 lab=a.lab.resolve(strict=True); qemu=a.qemu.resolve(strict=True)
 if lab.drive.upper()!="D:" or qemu.drive.upper()!="D:":raise RuntimeError("Lab and QEMU must be on D:")
 if shutil.disk_usage(lab).free<10*1024**3:raise RuntimeError("Insufficient D: free-space reserve")
 root=lab/"winmony-data"/"pc"; root.mkdir(parents=True,exist_ok=True)
 tag=uuid.uuid4().hex[:12]; disk=root/f"winmony-desktop-data-fscrypt-{tag}.qcow2"
 offline=lab/"fscrypt-probe"/"offline"; community=offline/"community/aarch64"; apk=community/"fscryptctl-1.3.0-r0.apk"
 if not apk.is_file() or not (community/"APKINDEX.tar.gz").is_file():raise RuntimeError("Missing signed Alpine fscryptctl package or signed repository index")
 iso=verified(lab/"images"/ISO); kernel=verified(lab/"images/alpine-direct-boot/vmlinuz-virt"); initrd=verified(lab/"images/alpine-direct-boot/initramfs-virt")
 img=qemu/"bin/qemu-img.exe"; exe=qemu/"bin/qemu-system-aarch64.exe"
 if not(img.is_file() and exe.is_file()):raise RuntimeError("Missing QEMU executables")
 if any("," in str(p) for p in (disk,offline,iso,kernel,initrd)):raise RuntimeError("Comma in QEMU device path")
 guest=GUEST
 if a.v1_probe:
  candidate=a.v1_probe.resolve(strict=True)
  if not candidate.is_relative_to(lab) or candidate.name!="guest-fscrypt-v1-probe":raise RuntimeError("Expected verified isolated v1 binary under lab")
  artifact=f"fscrypt-v1-probe-{tag}"; shutil.copy2(candidate,offline/artifact)
  needle="rm -f \"$key\" \"$plain\"\nprintf"
  if guest.count(needle)!=1:raise RuntimeError("Missing exact v2 completion boundary")
  guest=guest.replace(needle,"rm -f \"$key\" \"$plain\"\ncp /mnt/"+artifact+" /tmp/guest-fscrypt-v1-probe\nchmod 0700 /tmp/guest-fscrypt-v1-probe\n/tmp/guest-fscrypt-v1-probe /tmp/wmdata\nprintf",1)
 script=offline/f"fscrypt-probe-{tag}.sh"; script.write_text(guest,encoding="utf-8",newline="\n")
 log=lab/"fscrypt-probe"/f"fscrypt-{tag}.serial.log"
 env=os.environ.copy(); env["PATH"]=str(qemu/"bin")+os.pathsep+env.get("PATH",""); env["TEMP"]=env["TMP"]=r"D:\ToolCache\Temp"
 if disk.exists():raise RuntimeError("Refusing to reuse existing disk")
 subprocess.run([str(img),"create","-f","qcow2",str(disk),"16G"],check=True,env=env)
 info=json.loads(subprocess.check_output([str(img),"info","--output=json",str(disk)],env=env))
 if info.get("format")!="qcow2" or info.get("virtual-size")!=16*1024**3 or info.get("backing-filename"):raise RuntimeError("Unexpected disk metadata")
 # Confirm every virtual byte resolves to zero, before attaching this new
 # private disk to the guest. This is stronger than blkid's exit status.
 extents=json.loads(subprocess.check_output([str(img),"map","--output=json",str(disk)],env=env))
 end=0
 for extent in extents:
  if extent.get("start")!=end or not extent.get("zero") or extent.get("data") or extent.get("present"):raise RuntimeError("New disk contains a nonzero or allocated data extent")
  end+=extent["length"]
 if end!=16*1024**3:raise RuntimeError("Unexpected virtual extent coverage")
 print("WINMONY_HOST_NEW_QCOW2_ALL_ZERO_VERIFIED",flush=True)
 cmd=[str(exe),"-L",str(qemu/"share/qemu"),"-machine","virt","-accel","tcg,thread=multi,tb-size=128","-cpu","cortex-a76","-smp","2","-m","768","-kernel",str(kernel),"-initrd",str(initrd),"-append","modules=loop,squashfs,sd-mod,usb-storage quiet console=tty0 console=ttyAMA0","-drive",f"if=none,id=cd,media=cdrom,format=raw,readonly=on,file={iso}","-device","virtio-scsi-pci","-device","scsi-cd,drive=cd","-drive",f"if=none,id=data,format=qcow2,file={disk}","-device","virtio-blk-pci,drive=data,serial=WINMONYDATA","-drive",f"if=none,id=probe,format=raw,readonly=on,file=fat:{offline.as_posix()}","-device","virtio-blk-pci,drive=probe","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot"]
 print(f"ISOLATED_DISK={disk}\nSERIAL_LOG={log}",flush=True)
 proc=subprocess.Popen(cmd,cwd=lab,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
 chunks=queue.Queue()
 def reader():
  while True:
   b=os.read(proc.stdout.fileno(),4096)
   if not b:break
   chunks.put(b)
 threading.Thread(target=reader,daemon=True).start()
 ansi=re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])"); prompt="localhost:~#"; trusted=False; deadline=time.monotonic()+900
 with log.open("xb") as out:
  decoder=codecs.getincrementaldecoder("utf-8")("replace")
  def wait(predicate,timeout):
   buf=""; end=min(deadline,time.monotonic()+timeout)
   while time.monotonic()<end:
    try:b=chunks.get(timeout=.5)
    except queue.Empty:
     if proc.poll() is not None:break
     continue
    out.write(b);out.flush();buf=ansi.sub("",buf+decoder.decode(b)).replace("\r","")[-150000:]
    value=predicate(buf)
    if value is not None:return value,buf
   raise RuntimeError("Guest serial timeout or exit: "+buf[-1500:])
  def send(command):
   for b in (command+"\n").encode():
    proc.stdin.write(bytes([b]));proc.stdin.flush();time.sleep(.012)
  def receipt(command,timeout=120):
   nonlocal trusted
   token=uuid.uuid4().hex[:12]
   try:
    send(tagged_command(command,token))
    rc,output=wait(lambda s:completed_receipt(s,token,prompt),timeout)
   except Exception:
    trusted=False;raise
   print(output[-4500:],flush=True);print(f"RECEIPT {token} rc={rc}",flush=True)
   if rc!=0:raise RuntimeError(f"Guest action failed with {rc}")
   return output
  try:
   wait(lambda s:True if "localhost login:" in s else None,180);send("root")
   wait(lambda s:True if prompt in s else None,60);trusted=True
   receipt("mkdir -p /mnt && mount -o ro /dev/vdb1 /mnt && test -f /mnt/"+script.name)
   result=receipt("sh /mnt/"+script.name,480)
   for marker in ("WINMONY_FSCRYPT_POLICY_SET","WINMONY_FSCRYPT_WRITE_READ_VERIFIED","WINMONY_FSCRYPT_LOCKED_READ_DENIED","WINMONY_FSCRYPT_UNLOCK_READ_VERIFIED","WINMONY_FSCRYPT_TEST_PASS"):
    if not re.search(r"(?m)^"+marker+r"[ ]*$",result):raise RuntimeError("Missing actual guest result: "+marker)
   if a.v1_probe and not all(re.search(r"(?m)^"+m+r"$",result) for m in ("WINMONY_FSCRYPT_V1_POLICY_VERIFIED","WINMONY_FSCRYPT_V1_LOCKED_READ_DENIED","WINMONY_FSCRYPT_V1_RESTORED_READ_VERIFIED","WINMONY_FSCRYPT_V1_PASS")):raise RuntimeError("Missing actual v1 policy or lock/read result")
   send("poweroff");proc.wait(timeout=45);trusted=False
  finally:
   if proc.poll() is None:
    if trusted:
     try:send("sync; poweroff");proc.wait(timeout=30)
     except (OSError,subprocess.TimeoutExpired):pass
    if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
 subprocess.run([str(img),"check",str(disk)],check=True,env=env)
 print(f"WINMONY_ISOLATED_FSCRYPT_PASS={disk}",flush=True)
 return 0

if __name__=="__main__":raise SystemExit(main())
