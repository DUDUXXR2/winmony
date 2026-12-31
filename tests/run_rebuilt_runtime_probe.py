"""Execute rebuilt runtime and ordinary display protocol demo in isolated ARM64 Linux.

This is not an original HarmonyOS desktop or GPU acceleration test.
"""
from pathlib import Path
import argparse,codecs,os,queue,re,subprocess,sys,threading,time,uuid
from serial_receipt import tagged_command,completed_receipt
from run_pc_isolated_fscrypt_probe import verified,ISO

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--lab",type=Path,required=True);ap.add_argument("--qemu",type=Path,required=True);ap.add_argument("--llvm",type=Path,required=True);ap.add_argument("--display-bridge",type=Path,help="Explicit candidate bridge under the lab");ap.add_argument("--require-vsync-pressure",action="store_true");ap.add_argument("--bms-trace",action="store_true",help="Use diagnostic runtime and verify an actual translated BMS openat failure");ap.add_argument("--software-provision",action="store_true",help="Test new local software-only keys in isolated guest RAM; no real device identity");ap.add_argument("--storage-trace",action="store_true");ap.add_argument("--runtime-candidate",type=Path);ap.add_argument("--account-owner",action="store_true");ap.add_argument("--account-db-trace",action="store_true",help="Test metadata-only account DB mkdir success and failure in an empty guest");ap.add_argument("--bms-install-path-trace",action="store_true",help="Test real BMS path metadata observation on empty synthetic fixture paths");ap.add_argument("--virtgpu-candidate",type=Path,help="Only query actual Virgl guest capabilities; never equate this to rendered desktop");ap.add_argument("--virtgpu-venus",action="store_true",help="Check exposed Venus capset, not actual Vulkan rendering");a=ap.parse_args();
    if a.account_db_trace and (not a.runtime_candidate or a.account_owner or a.storage_trace or a.bms_trace or a.virtgpu_candidate or a.software_provision):raise RuntimeError("Account DB trace needs an explicit standalone candidate")
    if a.bms_install_path_trace and (not a.runtime_candidate or a.account_db_trace or a.account_owner or a.storage_trace or a.bms_trace or a.virtgpu_candidate or a.software_provision):raise RuntimeError("BMS path trace needs an explicit standalone candidate")
    if a.virtgpu_venus and not a.virtgpu_candidate:raise RuntimeError("Venus test requires a capability probe")
    lab=a.lab.resolve(strict=True);qemu=a.qemu.resolve(strict=True);llvm=a.llvm.resolve(strict=True);repo=Path(__file__).resolve().parents[1]
    if any(x.drive.upper()!="D:" for x in (lab,qemu,llvm)):raise RuntimeError("D: only")
    runtime=lab/"runtime-probe"
    chosen_runtime=(a.runtime_candidate or runtime/("msh-account-owner" if a.account_owner else "msh-storage-trace" if a.storage_trace else "msh-bms-trace" if a.bms_trace else "msh-spm-bootstrap")).resolve(strict=True)
    if not chosen_runtime.is_relative_to(lab):raise RuntimeError("Runtime candidate must be under lab")
    bridge=(a.display_bridge or runtime/"guest-display-bridge").resolve(strict=True)
    if not bridge.is_relative_to(lab):raise RuntimeError("Candidate must be under the lab")
    tag=uuid.uuid4().hex[:12];build=lab/"build"/("runtime-smoke-"+tag);build.mkdir(parents=True)
    env=os.environ.copy();env["TEMP"]=env["TMP"]=r"D:\ToolCache\Temp";env["PATH"]=str(qemu/"bin")+os.pathsep+str(llvm/"bin")+os.pathsep+env.get("PATH","")
    subprocess.run([str(llvm/"bin/clang.exe"),"-target","aarch64-linux-gnu","-c",str(repo/"tests"/("bms-install-path-trace-smoke.S" if a.bms_install_path_trace else "account-db-trace-smoke.S" if a.account_db_trace else "account-owner-smoke.S" if a.account_owner else "storage-trace-smoke.S" if a.storage_trace else "bms-trace-smoke.S" if a.bms_trace else "loader-smoke.S")),"-o",str(build/"hello.o")],env=env,check=True)
    subprocess.run([str(llvm/"bin/ld.lld.exe"),"-static","-o",str(build/"hello"),str(build/"hello.o")],env=env,check=True)
    import shutil
    for name,src in (("hello",build/"hello"),("msh-spm-bootstrap",chosen_runtime),("guest-display-bridge",bridge)):
        shutil.copy2(src,build/("input-"+name))
    if a.virtgpu_candidate:
        candidate=a.virtgpu_candidate.resolve(strict=True)
        if not candidate.is_relative_to(lab):raise RuntimeError("VirtGPU candidate must be under lab")
        shutil.copy2(candidate,build/"input-virtgpu-capabilities")
    if a.software_provision:shutil.copy2(repo/"compat/provision_droidmony_software_instance.sh",build/"input-provision.sh")
    iso=verified(lab/"images"/ISO);kernel=verified(lab/"images/alpine-direct-boot/vmlinuz-virt");initrd=verified(lab/"images/alpine-direct-boot/initramfs-virt")
    args=[str(qemu/"bin/qemu-system-aarch64.exe"),"-L",str(qemu/"share/qemu"),"-machine","virt","-accel","tcg,thread=multi,tb-size=128","-cpu","cortex-a76","-smp","2","-m","1024","-kernel",str(kernel),"-initrd",str(initrd),"-append","modules=loop,squashfs,sd-mod,usb-storage quiet console=tty0 console=ttyAMA0","-drive",f"if=none,id=cd,media=cdrom,format=raw,readonly=on,file={iso}","-device","virtio-scsi-pci","-device","scsi-cd,drive=cd","-drive",f"if=none,id=probe,format=raw,readonly=on,file=fat:{build.as_posix()}","-device","virtio-blk-pci,drive=probe","-device","virtio-gpu-pci","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot"]
    if a.virtgpu_candidate:
        args[args.index("virtio-gpu-pci")]="virtio-gpu-gl-pci,venus=on,blob=on,hostmem=256M" if a.virtgpu_venus else "virtio-gpu-gl-pci"
        args[args.index("-display")+1]="egl-headless"
    proc=subprocess.Popen(args,cwd=lab,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    q=queue.Queue()
    def reader():
        while True:
            b=os.read(proc.stdout.fileno(),4096)
            if not b:break
            q.put(b)
    threading.Thread(target=reader,daemon=True).start()
    decoder=codecs.getincrementaldecoder("utf-8")("replace");ansi=re.compile(r"\x1b(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])");sys.stdout.reconfigure(errors="backslashreplace");trusted=False
    log=build/"serial.log"
    with log.open("xb") as f:
        def wait(test,seconds):
            buf="";end=time.monotonic()+seconds
            while time.monotonic()<end:
                try:b=q.get(timeout=.5)
                except queue.Empty:
                    if proc.poll() is not None:break
                    continue
                f.write(b);f.flush();buf=ansi.sub("",buf+decoder.decode(b)).replace("\r","")[-100000:]
                value=test(buf)
                if value is not None:return value,buf
            raise RuntimeError("Guest console timeout: "+buf[-1500:])
        def send(c):
            for b in (c+"\n").encode():proc.stdin.write(bytes([b]));proc.stdin.flush();time.sleep(.009)
        def receipt(c,seconds):
            nonlocal trusted
            token=uuid.uuid4().hex[:12];send(tagged_command(c,token))
            try:rc,out=wait(lambda s:completed_receipt(s,token),seconds)
            except Exception:trusted=False;raise
            print(out[-6000:],flush=True);print("RECEIPT",token,rc,flush=True)
            if rc:raise RuntimeError("Guest test action failed")
            return out
        try:
            wait(lambda s:True if "localhost login:" in s else None,180);send("root");wait(lambda s:True if "localhost:~#" in s else None,60);trusted=True
            receipt("mkdir -p /mnt /tmp/smoke && mount -o ro /dev/vda1 /mnt && cp /mnt/input-hello /tmp/smoke/hello && chmod 0755 /tmp/smoke/hello",60)
            if a.bms_install_path_trace:receipt("mkdir -p /tmp/smoke/system/app/SceneBoard; : > /tmp/smoke/system/app/SceneBoard/SceneBoard.hap",30)
            if a.account_db_trace:receipt("mkdir -p /tmp/smoke/data/service/el1/public/database/os_account_mgr_service",30)
            if a.account_owner:receipt("mkdir -p /tmp/smoke/data/service/el1/public/account && chmod 0750 /tmp/smoke/data/service/el1/public/account",30)
            result=receipt("/mnt/input-msh-spm-bootstrap /tmp/smoke /hello hello",90)
            if not re.search(r"(?m)^WINMONY_LOADER_OK\s*$",result):raise RuntimeError("Missing genuine ELF loader output")
            print("WINMONY_REBUILT_RUNTIME_EXECUTION_PASS",flush=True)
            if a.bms_install_path_trace:
                if not re.search(r"(?m)^WMBMSPATH .*scope=bms-copy-temp nr=34 rc=-2\s*$",result):raise RuntimeError("Missing actual failed copy temp mkdir")
                if not re.search(r"(?m)^WMBMSPATH .*scope=scene-source nr=56 rc=[0-9]+\s*$",result):raise RuntimeError("Missing actual successful source open")
                matches=re.findall(r"(?m)^WMBMSPATH .*",result)
                if len(matches)!=2 or any("/data/" in x or "/system/" in x or "other-nonexistent" in x for x in matches):raise RuntimeError("Unexpected diagnostic path disclosure")
                send("poweroff")
                if proc.wait(timeout=45)!=0:raise RuntimeError("Isolated BMS path trace guest failed shutdown")
                trusted=False;print("WINMONY_SYNTHETIC_BMS_INSTALL_PATH_TRACE_PASS_NOT_ACTUAL_INSTALL",log,flush=True)
                return 0
            if a.account_db_trace:
                if not re.search(r"(?m)^WMACCOUNTDB .*scope=account-db-kvdb nr=34 rc=-2\s*$",result):raise RuntimeError("Missing actual failed account mkdir metadata")
                if not re.search(r"(?m)^WMACCOUNTDB .*scope=account-db-kvdb nr=34 rc=0\s*$",result):raise RuntimeError("Missing actual successful relative account mkdir metadata")
                if not re.search(r"(?m)^WMACCOUNTDB .*scope=user-app-account-kvdb nr=34 rc=-2\s*$",result):raise RuntimeError("Missing actual per-user app-account KV mkdir metadata")
                if re.search(r"(?m)^WMACCOUNTDB .*?/data/",result):raise RuntimeError("Dynamic account path must not appear in diagnostic")
                receipt("test -d /tmp/smoke/data/service/el1/public/database/os_account_mgr_service/kvdb",30)
                send("poweroff")
                if proc.wait(timeout=45)!=0:raise RuntimeError("Isolated account DB trace guest failed shutdown")
                trusted=False;print("WINMONY_SYNTHETIC_ACCOUNT_DB_TRACE_PASS_NOT_ORIGINAL_ACCOUNT",log,flush=True)
                return 0
            if a.account_owner:
                if not re.search(r"(?m)^WMOWNER .* nr=54 rc=0\s*$",result):raise RuntimeError("Missing actual owner metadata operation")
                actual=receipt("test \"$(stat -c '%u:%g:%a' /tmp/smoke/data/service/el1/public/account)\" = 0:0:750 && echo WINMONY_PHYSICAL_OWNER_AND_MODE_UNCHANGED",30)
                if "WINMONY_PHYSICAL_OWNER_AND_MODE_UNCHANGED" not in actual:raise RuntimeError("Physical owner/mode changed")
                print("WINMONY_SYNTHETIC_ACCOUNT_OWNER_METADATA_PASS",flush=True)
            if a.storage_trace:
                if not re.search(r"(?m)^WMSTORAGE .*scope=el2 nr=56 rc=-2\s*$",result):raise RuntimeError("Missing genuine translated storage error")
                if not re.search(r"(?m)^WMFSCRYPT .*request=400c6615 rc=-9\s*$",result):raise RuntimeError("Missing genuine translated fscrypt read-only ioctl error")
                print("WINMONY_SYNTHETIC_STORAGE_OPENAT_TRACE_PASS",flush=True)
                print("WINMONY_SYNTHETIC_FSCRYPT_IOCTL_TRACE_PASS",flush=True)
            if a.bms_trace:
                # No persistent runtime log directory is created for this synthetic launch;
                # the diagnostic runtime writes its actual result to stderr through the unique receipt.
                if not re.search(r"(?m)^WMFS .*scope=bms nr=56 .*rc=-2\s*$",result):raise RuntimeError("Missing translated BMS syscall receipt")
                print("WINMONY_SYNTHETIC_BMS_OPENAT_TRACE_PASS",flush=True)
            if a.virtgpu_candidate:
                receipt("modprobe virtio_gpu; sleep 4; echo WINMONY_VIRTGPU_KERNEL_EVIDENCE; dmesg | grep -iE 'virtio.*gpu|virgl|venus|drm|host visible|bar ' | tail -n 65; ls -l /dev/dri 2>&1; true",90)
                evidence=receipt("timeout 25 /mnt/input-virtgpu-capabilities",90)
                m=re.search(r"(?m)^WINMONY_VIRTGPU_CAPABILITIES_ACTUAL 3D=1 CAPSETS=0x([0-9a-f]+)\s*$",evidence)
                if not m:raise RuntimeError("No actual guest 3D capability")
                if a.virtgpu_venus and not(int(m[1],16)&(1<<4)):raise RuntimeError("Venus capset absent")
                print("WINMONY_ISOLATED_VENUS_CAPABILITY_PASS_NOT_VULKAN_RENDER" if a.virtgpu_venus else "WINMONY_ISOLATED_VIRGL_CAPABILITY_PASS_NOT_DESKTOP_OR_HARDWARE_RENDER",flush=True)
                send("poweroff")
                if proc.wait(timeout=45)!=0:raise RuntimeError("Isolated virtgpu guest failed shutdown")
                trusted=False;print("WINMONY_VIRTGPU_PROBE_EXIT_0",log,flush=True)
                return 0
            display=receipt("modprobe virtio_gpu && test -c /dev/fb0 && timeout 30 /mnt/input-guest-display-bridge --self-test",90)
            if not re.search(r"(?m)^WINMONY_DISPLAY_PROTOCOL_SELFTEST_OK [0-9]+x[0-9]+\s*$",display):raise RuntimeError("Missing display protocol test marker")
            if a.require_vsync_pressure and not re.search(r"(?m)^WINMONY_VSYNC_BACKPRESSURE_PASS\s*$",display):raise RuntimeError("Missing actual VSYNC backpressure marker")
            print("WINMONY_SYNTHETIC_GUEST_DISPLAY_PROTOCOL_PASS_NOT_DESKTOP",flush=True)
            if a.software_provision:
                receipt("mkdir -p /tmp/winiso /tmp/hmroot/data && mount -t iso9660 -o ro /dev/sr0 /tmp/winiso && apk add --no-network --repository /tmp/winiso/apks openssl",90)
                provision=receipt("sh /mnt/input-provision.sh /tmp/hmroot/data/.winmony-software-chip",150)
                if not re.search(r"(?m)^WINMONY_DROIDMONY_NEW_SOFTWARE_INSTANCE_PROVISIONED\s*$",provision):raise RuntimeError("Missing genuine software-only provision result")
                refusal=receipt("sh /mnt/input-provision.sh /tmp/hmroot/data/.winmony-software-chip; rc=$?; test \"$rc\" = 21",45)
                if not re.search(r"(?m)^WINMONY_EXISTING_SOFTWARE_CHIP_NOT_REPLACED\s*$",refusal):raise RuntimeError("No existing test instance refusal")
                print("WINMONY_SYNTHETIC_SOFTWARE_INSTANCE_PROVISION_PASS",flush=True)

            send("poweroff");proc.wait(timeout=45);trusted=False
        finally:
            if proc.poll() is None:
                if trusted:
                    try:send("poweroff");proc.wait(timeout=30)
                    except (OSError,subprocess.TimeoutExpired):pass
                if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
    print("WINMONY_REBUILT_RUNTIME_PROBE_EXIT_0",log,flush=True)
    return 0
if __name__=="__main__":raise SystemExit(main())
