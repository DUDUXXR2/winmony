"""Export only named original firmware linker inputs using a dedicated guest FAT directory.

Read-only verified partition mapping; no guest user data or keys are exposed.
Original firmware files stay untouched and exported binaries remain local to D:.
"""
from pathlib import Path
import argparse,codecs,hashlib,json,os,queue,re,subprocess,sys,threading,time,uuid
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import workflow
from run_pc_isolated_fscrypt_probe import verified,ISO
from serial_receipt import tagged_command,completed_receipt

NAMES=("ld-musl-aarch64.so.1","libc.so","libc++.so","libhilog.so","libhuks_ndk.z.so","libhuks_ndk.so","libhuks_ndk_api.z.so","libhuks.z.so","hks_compatibility_bin")

def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--lab",type=Path,required=True);ap.add_argument("--qemu",type=Path,required=True);a=ap.parse_args()
    lab=a.lab.resolve(strict=True);qemu=a.qemu.resolve(strict=True)
    if lab.drive.upper()!="D:" or qemu.drive.upper()!="D:":raise RuntimeError("D: only")
    record=workflow.record("pc")
    root=lab/"winmony-data/pc/partitions"
    manifest=json.loads((root/"verified-images.json").read_text(encoding="utf-8"))
    if not record or not record.get("known_sample") or record["sha256"]!=manifest["source_sha256"] or manifest["profile"]!="pc":raise RuntimeError("Unverified source")
    images=[x for x in manifest["images"] if x["name"] in ("system","vendor","sys_prod","chip_prod")]
    if not images or not any(x["name"]=="system" for x in images):raise RuntimeError("System partition missing")
    tag=uuid.uuid4().hex[:12];out=lab/"firmware-link-inputs"/tag;out.mkdir(parents=True,exist_ok=False)
    srcs={};lines=["#!/bin/sh","set -eu","set -o pipefail","mkdir -p /tmp/parts"]
    for i,x in enumerate(images):
        name=x["name"];p=Path(x["path"]).resolve(strict=True)
        if p.parent!=root.resolve() or p.name!=name+".img" or p.stat().st_size!=x["bytes"] or "," in str(p):raise RuntimeError("Untrusted image path")
        if sha(p)!=x["sha256"]:raise RuntimeError("Partition digest mismatch: "+name)
        fs=x["filesystem"]
        if fs not in ("erofs","ext4"):raise RuntimeError("Unrecognized filesystem")
        srcs[name]=p;dev="/dev/vd"+chr(ord("b")+i);mount="/tmp/parts/"+name
        lines.extend([f"mkdir -p {mount}",f"mount -t {fs} -o "+("ro,noload" if fs=="ext4" else "ro")+f" {dev} {mount}",
                      f"test \"$(awk '$2==\"{mount}\" {{print $1}}' /proc/mounts)\" = {dev}",
                      f"echo WINMONY_VERIFIED_READONLY_MOUNT={name}"])
    lines.extend(["mkdir -p /mnt/libs","test \"$(awk '$2==\"/mnt\" {print $1}' /proc/mounts)\" = /dev/vda1",
                  "count=0"])
    lines += [
        "for volume in "+" ".join("/tmp/parts/"+n for n in srcs)+"; do",
        " for sub in \"$volume\" \"$volume/$(basename \"$volume\")\"; do",
        "  for dir in \"$sub/lib64\" \"$sub/bin\"; do",
        "   [ -d \"$dir\" ] || continue",
        "   for name in "+" ".join(NAMES)+"; do",
        "    find \"$dir\" -maxdepth 4 -name \"$name\" -type f | while IFS= read -r path; do",
        "      resolved=$(readlink -f \"$path\")",
        "      case \"$resolved\" in \"$volume\"/*) ;; *) echo WINMONY_SKIP_OUTSIDE_IMAGE; continue;; esac",
        "      rel=$(printf '%s' \"$resolved\" | sed 's#^/tmp/parts/##')",
        "      case \"$rel\" in *..*|*[!A-Za-z0-9_./-]*) echo WINMONY_SKIP_UNSAFE_RELATIVE_NAME; continue;; esac",
        "      dest=\"/mnt/libs/$rel\"; mkdir -p \"$(dirname \"$dest\")\"",
        "      if [ -e \"$dest\" ]; then cmp -s \"$resolved\" \"$dest\"; else cp \"$resolved\" \"$dest\"; fi",
        "      echo WINMONY_EXPORTED_LOCAL_ELF=\"$rel\"; sha256sum \"$dest\"",
        "    done",
        "   done",
        "  done",
        " done",
        "done",
        "sync","echo WINMONY_LINK_INPUT_EXPORT_FINISHED"
    ]
    for name in reversed(list(srcs)):lines.append("umount /tmp/parts/"+name)
    (out/"export.sh").write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
    iso=verified(lab/"images"/ISO);kernel=verified(lab/"images/alpine-direct-boot/vmlinuz-virt");initrd=verified(lab/"images/alpine-direct-boot/initramfs-virt")
    args=[str(qemu/"bin/qemu-system-aarch64.exe"),"-L",str(qemu/"share/qemu"),"-machine","virt","-accel","tcg,thread=multi,tb-size=256","-cpu","cortex-a76","-smp","4","-m","1536","-kernel",str(kernel),"-initrd",str(initrd),"-append","modules=loop,squashfs,sd-mod,usb-storage quiet console=tty0 console=ttyAMA0","-drive",f"if=none,id=cd,media=cdrom,format=raw,readonly=on,file={iso}","-device","virtio-scsi-pci","-device","scsi-cd,drive=cd","-drive",f"if=none,id=exchange,format=raw,file=fat:rw:{out.as_posix()}","-device","virtio-blk-pci,drive=exchange"]
    for i,p in enumerate(srcs.values()):args += ["-drive",f"if=none,id=part{i},format=raw,readonly=on,file={p}","-device",f"virtio-blk-pci,drive=part{i}"]
    args+=["-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot"]
    env=os.environ.copy();env["TEMP"]=env["TMP"]=r"D:\ToolCache\Temp";env["PATH"]=str(qemu/"bin")+os.pathsep+env.get("PATH","");sys.stdout.reconfigure(errors="backslashreplace")
    proc=subprocess.Popen(args,cwd=lab,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    q=queue.Queue()
    def reader():
        while True:
            b=os.read(proc.stdout.fileno(),4096)
            if not b:break
            q.put(b)
    threading.Thread(target=reader,daemon=True).start()
    ansi=re.compile(r"\x1b(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])");decoder=codecs.getincrementaldecoder("utf-8")("replace");trusted=False
    log=out.parent/(tag+".serial.log")
    with log.open("xb") as f:
        def wait(test,seconds):
            buf="";end=time.monotonic()+seconds
            while time.monotonic()<end:
                try:b=q.get(timeout=.5)
                except queue.Empty:
                    if proc.poll() is not None:break
                    continue
                f.write(b);f.flush();buf=ansi.sub("",buf+decoder.decode(b)).replace("\r","")[-200000:];v=test(buf)
                if v is not None:return v,buf
            raise RuntimeError("Serial timeout: "+buf[-1800:])
        def send(c):
            for b in (c+"\n").encode():proc.stdin.write(bytes([b]));proc.stdin.flush();time.sleep(.009)
        def receipt(c,seconds):
            nonlocal trusted
            token=uuid.uuid4().hex[:12];send(tagged_command(c,token))
            try:rc,b=wait(lambda s:completed_receipt(s,token),seconds)
            except Exception:trusted=False;raise
            print(b[-15000:],flush=True);print("RECEIPT",token,rc,flush=True)
            if rc:raise RuntimeError("Guest export failed")
            return b
        try:
            wait(lambda s:True if "localhost login:" in s else None,180);send("root");wait(lambda s:True if "localhost:~#" in s else None,60);trusted=True
            receipt("modprobe erofs && modprobe ext4 && mkdir -p /mnt && mount -t vfat -o rw /dev/vda1 /mnt",60)
            result=receipt("sh /mnt/export.sh && sync && umount /mnt",480)
            if not re.search(r"(?m)^WINMONY_LINK_INPUT_EXPORT_FINISHED\s*$",result):raise RuntimeError("No actual export marker")
            send("poweroff");proc.wait(timeout=45);trusted=False
        finally:
            if proc.poll() is None:
                if trusted:
                    try:send("sync; poweroff");proc.wait(timeout=30)
                    except (OSError,subprocess.TimeoutExpired):pass
                if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
    remote={}
    for m in re.finditer(r"(?m)^([0-9a-f]{64})\s+/mnt/libs/([A-Za-z0-9_./-]+)\s*$",result):
        remote[m[2]]=m[1]
    if not remote:raise RuntimeError("No original link libraries exported")
    for rel,expected in remote.items():
        p=(out/"libs"/rel).resolve(strict=True)
        if not p.is_relative_to((out/"libs").resolve()) or p.name not in NAMES or sha(p)!=expected:raise RuntimeError("Exported link input mismatch: "+rel)
    receipt_path=out/"verified-export.json"
    receipt_path.write_text(json.dumps({"source_sha256":record["sha256"],"files":remote,"serial_log":str(log)},indent=2)+"\n",encoding="utf-8")
    print("WINMONY_LOCAL_LINK_INPUTS_VERIFIED",receipt_path,flush=True)
    return 0
if __name__=="__main__":raise SystemExit(main())
