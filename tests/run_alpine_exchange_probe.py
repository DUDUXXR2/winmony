"""Test isolated QEMU FAT file exchange as build-artifact transport, not HarmonyOS sharing."""
from pathlib import Path
import codecs,hashlib,os,queue,re,subprocess,sys,threading,time,uuid
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"tests"))
from serial_receipt import tagged_command,completed_receipt
from run_pc_isolated_fscrypt_probe import verified,ISO

def main():
    import argparse
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--lab",type=Path,required=True);ap.add_argument("--qemu",type=Path,required=True);a=ap.parse_args()
    lab=a.lab.resolve(strict=True);qemu=a.qemu.resolve(strict=True)
    if lab.drive.upper()!="D:" or qemu.drive.upper()!="D:":raise RuntimeError("D: only")
    tag=uuid.uuid4().hex[:12];directory=lab/"exchange-probe"/tag;directory.mkdir(parents=True,exist_ok=False)
    payload=("Winmony host-to-guest "+tag+"\n").encode("ascii");reply=("Winmony guest-to-host "+tag+"\n").encode("ascii")
    (directory/"host.txt").write_bytes(payload)
    iso=verified(lab/"images"/ISO);kernel=verified(lab/"images/alpine-direct-boot/vmlinuz-virt");initrd=verified(lab/"images/alpine-direct-boot/initramfs-virt")
    args=[str(qemu/"bin/qemu-system-aarch64.exe"),"-L",str(qemu/"share/qemu"),"-machine","virt","-accel","tcg,thread=multi,tb-size=128","-cpu","cortex-a76","-smp","2","-m","768","-kernel",str(kernel),"-initrd",str(initrd),"-append","modules=loop,squashfs,sd-mod,usb-storage quiet console=tty0 console=ttyAMA0","-drive",f"if=none,id=cd,media=cdrom,format=raw,readonly=on,file={iso}","-device","virtio-scsi-pci","-device","scsi-cd,drive=cd","-drive",f"if=none,id=exchange,format=raw,file=fat:rw:{directory.as_posix()}","-device","virtio-blk-pci,drive=exchange","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot"]
    env=os.environ.copy();env["TEMP"]=env["TMP"]=r"D:\ToolCache\Temp";env["PATH"]=str(qemu/"bin")+os.pathsep+env.get("PATH","")
    proc=subprocess.Popen(args,cwd=lab,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    q=queue.Queue()
    def reader():
        while True:
            b=os.read(proc.stdout.fileno(),4096)
            if not b:break
            q.put(b)
    threading.Thread(target=reader,daemon=True).start()
    decoder=codecs.getincrementaldecoder("utf-8")("replace");ansi=re.compile(r"\x1b(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])");sys.stdout.reconfigure(errors="backslashreplace");trusted=False
    log=directory.parent/(tag+".serial.log")
    with log.open("xb") as f:
        def wait(test,seconds):
            buf="";end=time.monotonic()+seconds
            while time.monotonic()<end:
                try:b=q.get(timeout=.5)
                except queue.Empty:
                    if proc.poll() is not None:break
                    continue
                f.write(b);f.flush();buf=ansi.sub("",buf+decoder.decode(b)).replace("\r","")[-80000:]
                value=test(buf)
                if value is not None:return value,buf
            raise RuntimeError("Guest console timeout: "+buf[-800:])
        def send(c):
            for b in (c+"\n").encode():proc.stdin.write(bytes([b]));proc.stdin.flush();time.sleep(.008)
        def receipt(c,seconds):
            nonlocal trusted
            token=uuid.uuid4().hex[:12];send(tagged_command(c,token))
            try:rc,out=wait(lambda s:completed_receipt(s,token),seconds)
            except Exception:trusted=False;raise
            print(out[-3000:],flush=True);print("RECEIPT",token,rc,flush=True)
            if rc:raise RuntimeError("Guest file exchange failed")
            return out
        try:
            wait(lambda s:True if "localhost login:" in s else None,180);send("root");wait(lambda s:True if "localhost:~#" in s else None,60);trusted=True
            sha=hashlib.sha256(payload).hexdigest()
            escaped=reply.decode("ascii").rstrip("\n")
            line="mkdir -p /tmp/exchange && mount -t vfat -o rw /dev/vda1 /tmp/exchange && test \"$(sha256sum /tmp/exchange/host.txt | cut -d' ' -f1)\" = "+sha+" && printf '%s\\n' '"+escaped+"' > /tmp/exchange/guest.txt && sync && umount /tmp/exchange && echo WINMONY_EXCHANGE_GUEST_WRITE_OK"
            buf=receipt(line,75)
            if not re.search(r"(?m)^WINMONY_EXCHANGE_GUEST_WRITE_OK\s*$",buf):raise RuntimeError("Missing actual receipt marker")
            send("poweroff");proc.wait(timeout=45);trusted=False
        finally:
            if proc.poll() is None:
                if trusted:
                    try:send("sync; poweroff");proc.wait(timeout=30)
                    except (OSError,subprocess.TimeoutExpired):pass
                if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
    if (directory/"host.txt").read_bytes()!=payload or (directory/"guest.txt").read_bytes()!=reply:raise RuntimeError("Host file exchange readback mismatch")
    print("WINMONY_ALPINE_FAT_EXCHANGE_PASS",directory,flush=True)
    return 0
if __name__=="__main__":raise SystemExit(main())
