"""Read original PC fstab and fscrypt configuration only, in an isolated ARM64 guest."""
from pathlib import Path
import base64,codecs,hashlib,json,os,queue,re,subprocess,sys,threading,time,uuid
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import workflow
from local_config import LocalConfig
from partition_paths import configured_overflow,verify_image_path
from serial_receipt import tagged_command,completed_receipt
from run_pc_isolated_fscrypt_probe import verified

def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

GUEST=r'''#!/bin/sh
set -eu
for item in system chip_prod vendor sys_prod cust; do
    root=/tmp/parts/$item
    [ ! -d "$root/$item/etc" ] || root="$root/$item"
    [ -d "$root" ] || continue
    find "$root" -maxdepth 5 -type f \( -iname '*fstab*' -o -name '*.para' -o -name '*.cfg' -o -name '*.prop' \) 2>/dev/null |
    while IFS= read -r f; do
        [ "$(wc -c < "$f")" -le 100000 ] || continue
        case "$f" in *fstab*) ;; *) grep -qiE 'fscrypt|fileencryption|file_encryption|encryptable|encryption_policy' "$f" || continue;; esac
        rel=$(printf '%s' "$f" | sed 's#^/tmp/parts/##')
        case "$rel" in *..*|*[!A-Za-z0-9_./-]*) continue;; esac
        echo "WINMONY_CFG_BEGIN=$rel"
        sha256sum "$f" | awk '{print "WINMONY_CFG_SHA=" $1}'
        base64 "$f"
        echo WINMONY_CFG_END
    done
done
echo WINMONY_ORIGINAL_FSCRYPT_NATIVE_STRING_BEGIN
root=/tmp/parts/system
[ ! -d "$root/system/bin" ] || root="$root/system"
for f in "$root/bin/init" "$root/bin/storage_daemon" "$root"/lib64/*fscrypt* "$root"/lib64/*fs_manager* "$root"/lib64/*fstab* "$root"/lib64/*storage* "$root"/lib64/*init*; do
    [ -f "$f" ] || continue
    [ "$(wc -c < "$f")" -le 50000000 ] || continue
    echo "WINMONY_NATIVE_FILE=$(basename "$f")"
    sha256sum "$f" | awk '{print "WINMONY_NATIVE_SHA=" $1}'
    strings "$f" | grep -iE '^[A-Za-z0-9_.-]*(fscrypt|fileencryption|file_encryption)[A-Za-z0-9_.=:-]*$|^fscrypt=|^const[.].*crypt' | grep -viE 'secret|password|token|credential' | sort -u | head -n 100
done
echo WINMONY_ORIGINAL_FSCRYPT_NATIVE_STRING_END
echo WINMONY_ORIGINAL_FSCRYPT_CONFIG_READ_PASS
'''

def main():
    cfg=LocalConfig(); exe,args=cfg.command(mapped=False); root=cfg.lab/"winmony-data/pc/partitions"
    manifest=json.loads((root/"verified-images.json").read_text(encoding="utf-8"));rec=workflow.record("pc")
    if manifest["source_sha256"]!=rec["sha256"] or not rec.get("known_sample"):raise RuntimeError("Manifest not verified")
    selected={x["name"]:x for x in manifest["images"]}
    tag=uuid.uuid4().hex[:12];out=cfg.lab/"fscrypt-config"/tag;out.mkdir(parents=True)
    inp=out/"input";inp.mkdir()
    script=inp/"fscrypt-config-read.sh";script.write_text(GUEST,encoding="utf-8",newline="\n")
    for flag in ("-bios","-boot"):
        i=args.index(flag);del args[i:i+2]
    args[args.index("-cpu")+1]="cortex-a76";args[args.index("-smp")+1]="2";args[args.index("-m")+1]="768";args[args.index("-accel")+1]="tcg,thread=multi,tb-size=64"
    kernel=verified(cfg.lab/"images/alpine-direct-boot/vmlinuz-virt");initrd=verified(cfg.lab/"images/alpine-direct-boot/initramfs-virt")
    args+=["-kernel",str(kernel),"-initrd",str(initrd),"-append","modules=loop,squashfs,sd-mod,usb-storage quiet console=tty0 console=ttyAMA0",
           "-drive",f"if=none,id=commands,format=raw,readonly=on,file=fat:{inp.as_posix()}","-device","virtio-blk-pci,drive=commands"]
    commands=["modprobe erofs","modprobe ext4","mkdir -p /mnt /tmp/parts","mount -o ro /dev/vda1 /mnt"]
    for i,name in enumerate(("system","chip_prod","vendor","sys_prod","cust")):
        row=selected[name];p=verify_image_path(root,row,configured_overflow());fs=row["filesystem"]
        if digest(p)!=row["sha256"] or fs not in ("ext4","erofs"):raise RuntimeError("Partition evidence changed")
        dev="/dev/vd"+chr(ord("b")+i);serial="CRYPTCFG"+str(i)
        args+=["-drive",f"if=none,id=part{i},format=raw,readonly=on,file={p}","-device",f"virtio-blk-pci,drive=part{i},serial={serial}"]
        commands += [f'test "$(cat /sys/block/{dev[5:]}/serial 2>/dev/null || cat /sys/block/{dev[5:]}/device/serial)" = {serial}',f'test "$(cat /sys/block/{dev[5:]}/ro)" = 1',
                     f"mkdir /tmp/parts/{name}",f"mount -t {fs} -o "+("ro,noload" if fs=="ext4" else "ro")+f" {dev} /tmp/parts/{name}"]
    env=os.environ.copy();env["TEMP"]=env["TMP"]=str(cfg.temp);env["PATH"]=str(cfg.qemu/"bin")+os.pathsep+env.get("PATH","")
    proc=subprocess.Popen([exe]+args,cwd=cfg.lab,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    q=queue.Queue()
    def reader():
        while True:
            b=os.read(proc.stdout.fileno(),4096)
            if not b:break
            q.put(b)
    threading.Thread(target=reader,daemon=True).start();decoder=codecs.getincrementaldecoder("utf-8")("replace");ansi=re.compile(r"\x1b(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])");trusted=False
    with (out/"serial.log").open("xb") as log:
        def wait(test,seconds):
            buf="";deadline=time.monotonic()+seconds
            while time.monotonic()<deadline:
                try:b=q.get(timeout=.5)
                except queue.Empty:
                    if proc.poll() is not None:break
                    continue
                log.write(b);log.flush();buf=ansi.sub("",buf+decoder.decode(b)).replace("\r","")[-6000000:]
                result=test(buf)
                if result is not None:return result,buf
            raise RuntimeError("Serial timeout: "+buf[-600:])
        def send(c):
            for b in (c+"\n").encode():proc.stdin.write(bytes([b]));proc.stdin.flush();time.sleep(.006)
        def receipt(c,seconds):
            token=uuid.uuid4().hex[:12];send(tagged_command(c,token));rc,s=wait(lambda t:completed_receipt(t,token),seconds)
            if rc:raise RuntimeError("Original read-only config query failed: "+s[-800:])
            print("CONFIG_RECEIPT",token,rc,flush=True)
            return s
        try:
            wait(lambda s:True if "localhost login:" in s else None,120);send("root");wait(lambda s:True if "localhost:~#" in s else None,60);trusted=True
            receipt(" && ".join(commands),180)
            result=receipt("sh /mnt/fscrypt-config-read.sh",600)
            if not re.search(r"(?m)^WINMONY_ORIGINAL_FSCRYPT_CONFIG_READ_PASS\s*$",result):raise RuntimeError("No actual configuration marker")
            send("poweroff");proc.wait(timeout=45);trusted=False
        finally:
            if proc.poll() is None:
                if trusted:
                    try:send("poweroff");proc.wait(timeout=30)
                    except (OSError,subprocess.TimeoutExpired):pass
                if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
    rows={}
    for m in re.finditer(r"(?ms)^WINMONY_CFG_BEGIN=([A-Za-z0-9_./-]+)\nWINMONY_CFG_SHA=([a-f0-9]{64})\n([A-Za-z0-9+/=\n]+?)^WINMONY_CFG_END\s*$",result):
        rel,sha,encoded=m.groups();data=base64.b64decode("".join(encoded.split()),validate=True);p=(out/"configs"/rel).resolve()
        if not p.is_relative_to((out/"configs").resolve()) or hashlib.sha256(data).hexdigest()!=sha:raise RuntimeError("Config SHA/path mismatch")
        p.parent.mkdir(parents=True,exist_ok=True)
        if p.exists() and digest(p)!=sha:raise RuntimeError("Config changed during repeat")
        if not p.exists():p.write_bytes(data)
        rows[rel]=sha
    if not rows or not any("fstab" in p.lower() for p in rows):raise RuntimeError("No verified original fstab")
    (out/"receipt.json").write_text(json.dumps({"source_sha256":manifest["source_sha256"],"files":rows},indent=2),encoding="utf-8")
    print("WINMONY_ORIGINAL_FSCRYPT_CONFIGS_VERIFIED",len(rows),out,flush=True)
if __name__=="__main__":main()
