"""Boot PC services. --trace-bms discards data disk changes on QEMU exit."""
from __future__ import annotations
import json, os, pathlib, queue, re, subprocess, threading, time, sys, socket
BASE=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(BASE))
import workflow
from pc_capabilities import require_pc
from desktop import LocalConfig, ANSI

EARLY_FILTER = 'Rdb|RDB|Sqlite|SQLite|bmsdb|CreateTable|no such table|rebuild|BMSInstaller|render_service/|kill.*foundation'

def early_filter():
    if len(EARLY_FILTER.encode('utf-8')) > 127:
        raise ValueError('Guest hilog -e accepts at most 127 bytes')
    return EARLY_FILTER

def select_disk(directory, checkpoint):
    if checkpoint is not None and not re.fullmatch(r'bms-[0-9]{19}-(?:copy|[0-9]{8}-[0-9]{6})\.qcow2', checkpoint):
        raise ValueError('Expected the filename of a local PC BMS checkpoint')
    name = checkpoint or 'winmony-desktop-data-fscrypt-clean.qcow2'
    disk = (directory / name).resolve(strict=True)
    if disk.parent != directory.resolve() or disk.name != name or ',' in str(disk):
        raise RuntimeError('Unexpected virtual data disk')
    return disk
def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace-bms', action='store_true',
                        help='capture early RDB logs on a temporary data disk overlay')
    parser.add_argument('--profile-owner', action='store_true',
                        help='test directory ownership on the temporary overlay only')
    parser.add_argument('--checkpoint', help='PC BMS backup filename, always boot with temporary writes')
    parser.add_argument('--minutes', type=int, default=30, help='live guest observation time, 1 to 180 minutes')
    options = parser.parse_args()
    if not 1 <= options.minutes <= 180:
        parser.error('Expected 1 to 180 minutes')
    trace = options.trace_bms or options.profile_owner or options.checkpoint is not None
    cfg=LocalConfig();exe,args=cfg.command(mapped=True);root=cfg.lab/'winmony-data'/'pc'/'partitions'
    require_pc(exe)
    import hashlib
    direct=cfg.lab/'images'/'alpine-direct-boot'
    for fn,sha in [('vmlinuz-virt','76c75d9e2f489ff3616ab70108891d4a5966e5dd96065a4bd17f0738c213e85a'),('initramfs-virt','ffaef9a2cdd0bb32a5605a79e7fdf4135f5b86c298eb0fd85ceb72498620e7c5')]:
        if hashlib.sha256((direct/fn).read_bytes()).hexdigest()!=sha:raise RuntimeError('Direct boot image hash mismatch')
    for flag in ('-bios','-boot'):
        n=args.index(flag);del args[n:n+2]
    args+=['-kernel',str(direct/'vmlinuz-virt'),'-initrd',str(direct/'initramfs-virt'),'-append','modules=loop,squashfs,sd-mod,usb-storage quiet console=tty0 console=ttyAMA0']
    raw=json.loads((root/'verified-images.json').read_text(encoding='utf-8'));record=workflow.record('pc')
    if raw['source_sha256']!=record['sha256'] or raw['profile']!='pc':raise RuntimeError('Partition receipt mismatch')
    images=raw['images'];allowed={'system','chip_prod','sys_prod','vendor','anco_hmos','cust','version'}
    for i,x in enumerate(images):
        name=x['name'];p=pathlib.Path(x['path']).resolve(strict=True)
        if name not in allowed or p.parent!=root.resolve() or p.name!=name+'.img' or p.stat().st_size!=x['bytes'] or ',' in str(p):raise RuntimeError('Unsafe image mapping')
        mode=x.get('filesystem')
        if mode not in ('erofs','ext4'):raise RuntimeError('Unrecognized filesystem')
        args+=['-drive',f'if=none,id=part{i},format=raw,readonly=on,file={p}','-device',f'virtio-blk-pci,drive=part{i}']
    data_disk=select_disk(root.parent, options.checkpoint)
    qi=json.loads(subprocess.check_output([str(cfg.qemu/'bin'/'qemu-img.exe'),'info','--output=json',str(data_disk)],env={**os.environ,'PATH':str(cfg.qemu/'bin')+os.pathsep+os.environ.get('PATH','')},text=True))
    if qi.get('format')!='qcow2' or qi.get('virtual-size')!=16*1024**3 or qi.get('backing-filename'):raise RuntimeError('Unexpected data disk format')
    blank=qi.get('actual-size')==197120
    if options.checkpoint:
        if blank:
            raise RuntimeError('Cannot resume an empty checkpoint')
        subprocess.run([str(cfg.qemu/'bin'/'qemu-img.exe'),'check','-q',str(data_disk)],check=True)
    transient = ',snapshot=on' if trace else ''
    args+=['-drive',f'if=none,id=winmonydata,format=qcow2,file={data_disk}{transient}','-device','virtio-blk-pci,drive=winmonydata,serial=WINMONYDATACLEAN']
    data_dev='/dev/vd'+chr(ord('b')+len(images))
    args+=['-device','virtio-gpu-pci','-device','virtio-keyboard-pci','-device','virtio-mouse-pci'];
    with socket.socket() as reserve:reserve.bind(('127.0.0.1',0));qmp_port=reserve.getsockname()[1]
    args+=['-qmp',f'tcp:127.0.0.1:{qmp_port},server=on,wait=off'];args[args.index('-cpu')+1]='cortex-a76';hostfree=__import__('host_resources').discover().available_mib; guest_mem=2304 if hostfree>=4608 else 1792 if hostfree>=3000 else 1536; args[args.index('-m')+1]=str(guest_mem); args[args.index('-accel')+1]='tcg,thread=multi,tb-size=128' if hostfree<3000 else 'tcg,thread=multi,tb-size=256';args[args.index('-display')+1]='sdl'; args+=['-name','HarmonyOS PC1 - actual guest']; print('WINMONY_HOSTFREE_MIB',hostfree,'GUEST_MIB',guest_mem,flush=True);args[args.index('-smp')+1]='4';env=os.environ.copy();env['PATH']=str(cfg.qemu/'bin')+os.pathsep+env.get('PATH','');env['TEMP']=str(cfg.temp);env['TMP']=str(cfg.temp)
    workflow.event('services','in_progress','六个 PC 分区镜像SHA已验证，启动离线客体进行只读挂载')
    model=record['model'];assert re.fullmatch(r'[A-Z0-9-]{3,24}',model), 'invalid firmware model'
    script=cfg.lab/'runtime-probe'/'pc-live-droidmony-fresh-probe.sh'; lines=['#!/bin/sh','set -e','mkdir -p /tmp/parts /tmp/hmroot']
    for i,x in enumerate(images):
        name=x['name'];dev='/dev/vd'+chr(ord('b')+i);part='/tmp/parts/'+name;opts='ro,noload' if x['filesystem']=='ext4' else 'ro'
        lines += [f'mkdir -p {part} /tmp/hmroot/{name}',f'mount -t {x["filesystem"]} -o {opts} {dev} {part}',f'if [ -d {part}/{name} ]; then mount --bind {part}/{name} /tmp/hmroot/{name}; else mount --bind {part} /tmp/hmroot/{name}; fi',f'echo WINMONY_MOUNT_OK={name}']
    lines += [
        'mkdir -p /tmp/hmroot/data /tmp/winiso',
        f'test -b {data_dev}',
        f'TEST_SERIAL=$(cat /sys/block/{data_dev.split("/")[-1]}/serial 2>/dev/null || cat /sys/block/{data_dev.split("/")[-1]}/device/serial 2>/dev/null || true)',
        'test "$TEST_SERIAL" = WINMONYDATACLEAN',
        f'test "$(cat /sys/block/{data_dev.split("/")[-1]}/size)" = 33554432',
        f'if ! blkid {data_dev} | grep -q TYPE=; then '+('mount -t iso9660 -o ro /dev/sr0 /tmp/winiso; apk add --no-network --repository /tmp/winiso/apks e2fsprogs; mkfs.ext4 -F -O encrypt -L WINMONYDATA '+data_dev if blank else 'echo WINMONY_DATA_DISK_FORMAT_UNEXPECTED; exit 2')+'; fi',
        f'blkid {data_dev} | grep -q WINMONYDATA',
        f'mount -t ext4 -o rw,noatime {data_dev} /tmp/hmroot/data',
        'df -m /tmp/hmroot/data',
        ('printf "Winmony independent fresh virtual instance with fscrypt\\n" > /tmp/hmroot/data/.winmony-data-volume' if blank else 'test -f /tmp/hmroot/data/.winmony-data-volume'),'echo WINMONY_PERSISTENT_DATA_DISK_MOUNTED','if /mnt/guest-fscrypt-probe /tmp/hmroot/data; then echo WINMONY_REAL_FSCRYPT_SELFTEST_PASS; else echo WINMONY_REAL_FSCRYPT_SELFTEST_FAIL; fi','if modprobe zram 2>/dev/null && [ -b /dev/zram0 ] && [ -w /sys/block/zram0/disksize ]; then if [ "$(cat /sys/block/zram0/disksize)" = 0 ]; then echo lz4 > /sys/block/zram0/comp_algorithm 2>/dev/null || true; echo 402653184 > /sys/block/zram0/disksize; mkswap /dev/zram0 >/dev/null 2>&1 && swapon /dev/zram0 || true; fi; fi; cat /proc/swaps; echo WINMONY_GUEST_RAM_PROBE',
    ]
    lines += ['cd /tmp/hmroot','ln -s system/lib lib; ln -s system/bin bin; ln -s system/etc etc; ln -s system/usr usr; ln -s system/bin/init init; ln -s vendor chipset','mkdir -p /tmp/run data/log/hilog data/log/dict dev/unix/socket dev/__parameters__ dev/memcg dev/cpuset dev/cpuctl log mnt/sandbox storage config tmp sys proc updater eng_system eng_chipset module_update','mkdir -p .fake/proc', 'echo WINMONY_FIRMWARE_VARIANTS', 'ls -1 sys_prod/variant/hw_oem || true', f'model={model}', 'test -d sys_prod/variant/hw_oem/"$model" && profile="devmodel=$model certifiedModel=$model" || profile=""', 'test -d cust/hw/cn && country=vendorcountry=hw/cn || country=""', 'printf \"%s\\n\" \"ohos.boot.hardware=msh ohos.boot.mode=normal ohos.boot.sn=0 oemmode=normal $profile $country quiet\" > .fake/proc/cmdline', 'echo WINMONY_PROFILE_INPUT', 'cat .fake/proc/cmdline','modprobe overlay || true','mkdir -p /tmp/winmony-overlay/vendor/upper /tmp/winmony-overlay/vendor/work /tmp/winmony-overlay/vendor/merged','mount -t overlay overlay -o lowerdir=/tmp/hmroot/vendor,upperdir=/tmp/winmony-overlay/vendor/upper,workdir=/tmp/winmony-overlay/vendor/work /tmp/winmony-overlay/vendor/merged','test -d /tmp/winmony-overlay/vendor/merged/etc','printf \"%s\\n\" \"# Virtual guest partitions already mounted read-only by Winmony\" \"/dev/msh/misc /misc none none nofail\" > /tmp/winmony-overlay/vendor/merged/etc/fstab.msh','mount --bind /tmp/winmony-overlay/vendor/merged /tmp/hmroot/vendor','echo WINMONY_FSTAB_READY','cat vendor/etc/fstab.msh','mkdir -p /tmp/winmony-overlay/system/upper /tmp/winmony-overlay/system/work /tmp/winmony-overlay/system/merged','mount -t overlay overlay -o lowerdir=/tmp/hmroot/system,upperdir=/tmp/winmony-overlay/system/upper,workdir=/tmp/winmony-overlay/system/work /tmp/winmony-overlay/system/merged','/mnt/libc-stubgen /tmp/hmroot/system/lib/ld-musl-aarch64.so.1 /tmp/winmony-libc-patched /tmp/winmony-libc-stubs','cp /tmp/winmony-libc-patched /tmp/winmony-overlay/system/merged/lib/ld-musl-aarch64.so.1','cp /tmp/winmony-libc-stubs /tmp/winmony-overlay/system/merged/lib/ld-musl-aarch64.so.1.stubs','mount --bind /tmp/winmony-overlay/system/merged /tmp/hmroot/system','echo WINMONY_DIRECT_STUBS_READY','mkdir -p /tmp/hmroot/dev/pids /sys/fs/cgroup','test -f /sys/fs/cgroup/cgroup.procs || mount -t cgroup2 none /sys/fs/cgroup','mkdir -p /sys/fs/cgroup/winmony-guest','mount --bind /sys/fs/cgroup/winmony-guest /tmp/hmroot/dev/pids','test -f /tmp/hmroot/dev/pids/cgroup.procs','echo WINMONY_REAL_GUEST_CGROUP_READY','echo WINMONY_GUEST_CPU_FEATURES','grep -m 1 Features /proc/cpuinfo || true','modprobe virtio_gpu || true','test -c /dev/fb0','echo WINMONY_DISPLAY_SYNTHETIC_SELFTEST_BEGIN','timeout 15 /mnt/guest-display-bridge --self-test','echo WINMONY_DISPLAY_SYNTHETIC_SELFTEST_END','w=$(cat /sys/class/graphics/fb0/stride); h=$(cut -d, -f2 /sys/class/graphics/fb0/virtual_size); dd if=/dev/zero of=/dev/fb0 bs=$w count=$h 2>/dev/null','test -f vendor/lib64/libdisplay_composer_vdi_impl.z.so','test -f vendor/lib64/passthrough/indirect/libdisplay_buffer_vdi_impl.z.so','cp /mnt/libdisplay_composer_vdi_impl.z.so vendor/lib64/libdisplay_composer_vdi_impl.z.so','cp /mnt/libdisplay_buffer_vdi_impl.z.so vendor/lib64/passthrough/indirect/libdisplay_buffer_vdi_impl.z.so','echo WINMONY_ACTUAL_VDI_OVERLAY_READY','echo WINMONY_DROIDMONY_REAL_SOFTWARE_CHIP_BEGIN','test -f vendor/lib64/passthrough/indirect/libhuks_ca_hdi.z.so','test -f vendor/lib64/libpin_auth_interface_service_3.0.z.so','test -f vendor/lib64/libuser_auth_interface_service_4.1.z.so','if [ ! -d data/.winmony-software-chip ]; then if find data/service/el1/public/huks_service data/data/huks_service -type f 2>/dev/null | grep -q .; then echo WINMONY_OLD_KEYSTORE_PRESENT_DO_NOT_REPLACE; exit 21; fi; if [ ! -f /tmp/winiso/apks/aarch64/APKINDEX.tar.gz ]; then mount -t iso9660 -o ro /dev/sr0 /tmp/winiso; fi; for f in /mnt/libcrypto3-3.5.10-r0.apk /mnt/libssl3-3.5.10-r0.apk /mnt/openssl-3.5.10-r0.apk; do apk verify "$f"; done; apk add --force-non-repository --no-network --repository /tmp/winiso/apks /mnt/libcrypto3-3.5.10-r0.apk /mnt/libssl3-3.5.10-r0.apk /mnt/openssl-3.5.10-r0.apk; sh /mnt/provision_droidmony_software_instance.sh /tmp/hmroot/data/.winmony-software-chip; fi','test "$(wc -c < data/.winmony-software-chip/huks/root)" = 32; test "$(wc -c < data/.winmony-software-chip/huks/token)" = 64; cmp -s data/.winmony-software-chip/huks/token data/.winmony-software-chip/user_auth/token','for n in root.der ca.der device.der device.key anon_root.der anon_ca.der anon_dev.der anon_ca.key anon_dev.key; do test -s "data/.winmony-software-chip/huks/$n" || exit 32; done; echo WINMONY_NEW_SOFTWARE_CHAIN_FILES_PRESENT','test -f data/.winmony-software-chip/provenance; chmod 0700 data/.winmony-software-chip data/.winmony-software-chip/huks data/.winmony-software-chip/user_auth data/.winmony-software-chip/pin_auth; chmod 0600 data/.winmony-software-chip/huks/root data/.winmony-software-chip/huks/token data/.winmony-software-chip/user_auth/token','mkdir -p dev/msh_tee; mount --bind data/.winmony-software-chip dev/msh_tee; mount -o remount,bind,ro dev/msh_tee','cp /mnt/droidmony-libhuks_ca_hdi.z.so vendor/lib64/passthrough/indirect/libhuks_ca_hdi.z.so','cp /mnt/droidmony-libpin_auth_interface_service_3.0.z.so vendor/lib64/libpin_auth_interface_service_3.0.z.so','cp /mnt/droidmony-libuser_auth_interface_service_4.1.z.so vendor/lib64/libuser_auth_interface_service_4.1.z.so','if [ ! -e system/bin/hks_compatibility_bin ]; then cp /mnt/public-ohos-hks_compatibility_bin system/bin/hks_compatibility_bin; chmod 0755 system/bin/hks_compatibility_bin; fi','cp /mnt/guest-huks-ndk-probe-v2 system/bin/winmony-huks-probe; chmod 0755 system/bin/winmony-huks-probe','echo WINMONY_DROIDMONY_REAL_SOFTWARE_CHIP_INSTALLED_NO_HARDWARE_ATTESTATION','echo WINMONY_PREPARE_ONLY_EMPTY_STORAGE_MOUNTPOINT_PARENTS','for d in data/storage data/storage/el1 data/storage/el2; do if [ ! -e "$d" ]; then mkdir -m 0711 "$d"; echo WINMONY_EMPTY_STORAGE_MOUNTPOINT_CREATED="$d"; else test -d "$d"; echo WINMONY_STORAGE_MOUNTPOINT_EXISTS="$d"; fi; done','ls -ld data/storage data/storage/el1 data/storage/el2','cmp -s /mnt/guest-huks-ndk-probe-v2 system/bin/winmony-huks-probe; echo WINMONY_NATIVE_DIAGNOSTIC_BINARY_V2_VERIFIED','echo WINMONY_ROOT_READY','/mnt/msh-spm-bootstrap -d /tmp/hmroot >/tmp/msh-daemon.log 2>&1 &','sleep 1','test -s /tmp/run/arena','echo WINMONY_RUNTIME_READY', 'echo WINMONY_PROFILE_READBACK', '/mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/toybox toybox cat /proc/cmdline || true','/mnt/guest-display-bridge /tmp/run/arena /dev/fb0 >/tmp/actual-display-bridge.log 2>&1 &','sleep 1','grep WINMONY_DISPLAY_BRIDGE_LISTEN /tmp/actual-display-bridge.log','modprobe virtio_input || true','/mnt/guest-input-bridge /tmp/run/arena >/tmp/input-bridge.log 2>&1 &','echo WINMONY_ORIGINAL_VDI_ABI','for v in /tmp/parts/vendor/vendor /tmp/parts/vendor; do if [ -f "$v/lib64/libdisplay_composer_vdi_impl.z.so" ]; then /mnt/guest-vdi-elf-symbols "$v/lib64/libdisplay_composer_vdi_impl.z.so" "$v/lib64/passthrough/indirect/libdisplay_buffer_vdi_impl.z.so" /tmp/hmroot/vendor/lib64/libdisplay_composer_vdi_impl.z.so || true; break; fi; done','mkdir -p vendor/lib64/passthrough system/bin','cp /mnt/libvk_swiftshader.so vendor/lib64/passthrough/libvk_swiftshader.so','cp /mnt/libvk_swiftshader.so system/lib64/libvk_swiftshader.so','cp /mnt/vulkan.winmony-trace.so vendor/lib64/passthrough/vulkan.winmony-trace.so','cp /mnt/guest-swiftshader-v12-probe system/bin/winmony-swiftshader-probe','chmod 0755 system/bin/winmony-swiftshader-probe','echo WINMONY_VK_REFERENCE_DIRECT','echo WINMONY_PREVIOUS_DIRECT_PROBE_NOT_REPEATED','test -d vendor/etc/vulkan/icd.d','mkdir -p /tmp/winmony-vulkan-icd','printf "%s\\n" \'{"file_format_version":"1.0","ICD":{"library_path":"/vendor/lib64/passthrough/libvk_swiftshader.so","api_version":"1.1.0"}}\' > /tmp/winmony-vulkan-icd/vulkan_driver_v210.json','mount --bind /tmp/winmony-vulkan-icd vendor/etc/vulkan/icd.d','echo WINMONY_DIRECT_API_LOADER_NAMED','cp /mnt/libwinmony-vulkan-external-trace.so system/lib64/libwinmony_reference_vulkan.so','echo WINMONY_PREVIOUS_REFERENCE_PROBE_NOT_REPEATED','echo WINMONY_DIRECT_API_LOADER_NAMED_VERIFIED','test -f system/lib64/libvulkan.so','if [ -L system/lib64/libvulkan.so ]; then rm system/lib64/libvulkan.so; fi','cp /mnt/libwinmony-vulkan-external-trace.so system/lib64/libvulkan.so','if [ -d system/lib64/platformsdk ] && [ -f system/lib64/platformsdk/libvulkan.so ]; then if [ -L system/lib64/platformsdk/libvulkan.so ]; then rm system/lib64/platformsdk/libvulkan.so; fi; cp /mnt/libwinmony-vulkan-external-trace.so system/lib64/platformsdk/libvulkan.so; fi','echo WINMONY_DIRECT_API_LOADER_INTEGRATION','echo WINMONY_PREVIOUS_LOADER_PROBE_NOT_REPEATED','echo WINMONY_VK_1_2_REQUEST_PROBE','echo WINMONY_PREVIOUS_VK12_PROBE_NOT_REPEATED','cp /mnt/guest-vulkan-external-native-api-probe system/bin/winmony-external-native-api-probe','chmod 0755 system/bin/winmony-external-native-api-probe','echo WINMONY_TWO_NATIVE_EXTENSIONS_PROBE','echo WINMONY_PREVIOUS_NATIVE_EXTENSIONS_PROBE_NOT_REPEATED','echo WINMONY_GRAPHICS_SETUP_REUSED_NOT_REVALIDATED','env PATH=/system/bin:/bin:/sbin /mnt/msh-spm-bootstrap 1/tmp/hmroot /system/bin/init /bin/init --second-stage 0 >/tmp/init.log 2>&1 &','echo INIT_PID=$!','sleep 10','echo WINMONY_LIVE_ORIGINAL_INIT_STARTED']
    if trace:
        binary = 'msh-bms-owner' if options.profile_owner else 'msh-bms-trace'
        if not (script.parent/binary).is_file():
            raise RuntimeError('Build the isolated runtime using tests/build_bms_trace.ps1')
        lines = [line.replace('/mnt/msh-spm-bootstrap 1/tmp/hmroot',
                              f'/mnt/{binary} 1/tmp/hmroot') for line in lines]
        lines.insert(lines.index('echo INIT_PID=$!')-1, r"""
        t=/sys/kernel/tracing/instances/winmony
        if mkdir "$t" 2>/dev/null && [ -e "$t/events/signal/signal_generate/filter" ]; then
            echo 64 > "$t/buffer_size_kb" &&
            echo 'sig == 9 || sig == 15' > "$t/events/signal/signal_generate/filter" &&
            echo 1 > "$t/events/signal/signal_generate/enable" &&
            echo WINMONY_SIGNAL_TRACE_ENABLED || echo WINMONY_SIGNAL_TRACE_UNAVAILABLE
        fi
        echo WINMONY_BEFORE_INIT_METADATA
        for d in system vendor chip_prod sys_prod; do
            for f in $(grep -lE '((stop|restart|reset) +foundation|/system/bin/render_service)' "$d"/etc/init/*.cfg 2>/dev/null); do
                [ -f "$f" ] || continue
                echo "WINMONY_SERVICE_POLICY=$f"
                grep -E '"name"|on-restart|onrestart|critical|restart |reset |stop |start |render_service|foundation|timeout' "$f" | cut -c1-240
            done
        done
        for p in /data/service/el1/public/profiles /data/service/el1/public/bms/bundle_manager_service; do
            ls -ldn "/tmp/hmroot$p" || true
            timeout 15 /mnt/msh-bms-trace /tmp/hmroot /system/bin/toybox toybox ls -ldn "$p" || true
        done
        grep '^WMFS ' /tmp/run/rt.log | head -n 20
        """.replace('msh-bms-trace',binary))
        # Capture before the short hilog ring rolls over. Keep output in guest tmpfs.
        lines.insert(lines.index('echo INIT_PID=$!')+1, r"""(
            umask 077
            for i in $(seq 1 120); do
                if pidof hilogd >/dev/null; then
                    timeout 1500 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -e '@EARLY_FILTER@' 2>&1 | head -c 4194304 > /tmp/bms-init.log
                    grep -q 'CODE: -44' /tmp/bms-init.log && break
                    [ "$(wc -c </tmp/bms-init.log)" -gt 2048 ] && break
                fi
                sleep 1
            done
        ) </dev/null >/tmp/bms-monitor.log 2>&1 &""".replace('@EARLY_FILTER@',early_filter()))
    script.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
    q=queue.Queue();proc=subprocess.Popen([exe]+args,cwd=cfg.lab,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    def reader():
        while True:
            b=os.read(proc.stdout.fileno(),4096)
            if not b:break
            q.put(b)
    threading.Thread(target=reader,daemon=True).start()
    deadline=time.monotonic()+3600;log=workflow.STATE/'pc-live-droidmony-fresh-console.log';prompt='localhost:~#';mount_ok=False;cli_ok=False;services_ok=False
    with log.open('wb') as out:
        def wait_for(marker,seconds=30):
            text='';end=min(deadline,time.monotonic()+seconds)
            while time.monotonic()<end:
                try:b=q.get(timeout=.5)
                except queue.Empty:
                    if proc.poll() is not None:break
                    continue
                out.write(b);out.flush();text=(text+ANSI.sub('',b.decode('utf-8','replace')).replace('\r',''))[-150000:]
                if marker in text:return text
            raise RuntimeError(f'Serial timeout waiting {marker}: {text[-700:]}')
        def send(cmd):
            for x in (cmd+'\n').encode():
                proc.stdin.write(bytes([x]));proc.stdin.flush();time.sleep(.018)
        serial_broken=False
        def cmd(command,timeout=25):
            nonlocal serial_broken
            if serial_broken: raise RuntimeError("Guest console requires resync; no command sent")
            # Unique marker, printed as a complete line by the guest shell only.
            # Input echo contains the format and token separately; never the marker.
            tag=__import__('uuid').uuid4().hex[:12]
            expr=r"(?m)^WINMONY_DONE_"+tag+r"=([0-9]+)[ ]*$"
            send(command+"; __wmrc=$?; printf '\\nWINMONY_DONE_%s=%d\\n' '"+tag+"' \"$__wmrc\"")
            t=""; end=min(deadline,time.monotonic()+max(timeout,105))
            while time.monotonic()<end:
                try: b=q.get(timeout=.5)
                except queue.Empty:
                    if proc.poll() is not None: break
                    continue
                out.write(b);out.flush();t=(t+ANSI.sub('',b.decode('utf-8','replace')).replace(chr(13),''))[-150000:]
                m=re.search(expr,t)
                if m and t.find(prompt,m.end())>=0:
                    return int(m.group(1)),t
            serial_broken=True
            # Send an interrupt only to our own isolated Alpine shell, then
            # stop issuing diagnostics until a new proven console is available.
            try: proc.stdin.write(bytes([3]));proc.stdin.flush()
            except (OSError,BrokenPipeError): pass
            raise RuntimeError("No unique guest receipt; serial marked unsafe")
        try:
            wait_for('localhost login:',90);send('root');wait_for(prompt)
            rc,_=cmd('mount -o ro /dev/vda1 /mnt');assert rc==0,'test folder mount failed'
            rc,output=cmd('sh /mnt/pc-live-droidmony-fresh-probe.sh',820)
            print(output[-10000:],flush=True)
            complete_log=log.read_text(encoding='utf-8',errors='replace');mount_ok=all(re.search(r'(?m)^WINMONY_MOUNT_OK='+re.escape(x['name'])+r'\s*$',complete_log) for x in images)
            if not mount_ok or rc!=0:raise RuntimeError('Fast service probe failed')
            workflow.event('rootfs','complete','PC verified read-only images mounted; previously verified native ARM64 toybox')
            workflow.event('services','in_progress','原版鸿蒙启动已提交；持续采集实时服务和桌面状态，无需反复重启。')
            try:
                with socket.create_connection(('127.0.0.1',qmp_port),timeout=10) as conn:
                    conn.settimeout(15); file=conn.makefile('rwb');json.loads(file.readline())
                    for seq,command,arguments in [(1,'qmp_capabilities',None),(2,'screendump',{'filename':str(workflow.STATE/'pc-live-droidmony-fresh-diagnostic.ppm').replace('\\','/')})]:
                        request={'execute':command,'id':seq}
                        if arguments:request['arguments']=arguments
                        file.write((json.dumps(request)+'\r\n').encode());file.flush()
                        while True:
                            got=json.loads(file.readline())
                            if got.get('id')==seq:
                                if 'error' in got:raise RuntimeError(str(got['error']))
                                break
                    print('PC_DISPLAY_DIAGNOSTIC_SCREENSHOT_SAVED',flush=True)
            except Exception as e:print('DISPLAY_CAPTURE_FAILED',str(e),flush=True)
            finally:
                if 'file' in locals():
                    try: file.close()
                    except OSError: pass
            # Only scoped guest actions from this local test request file are allowed.
            root=workflow.STATE
            request_file=root/'live-guest-request.json'
            receipt_file=root/'live-guest-receipt.json'
            available={
                'install_failures':"""timeout 45 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -z 150 -e 'TransactInstalldCmd|install system bundle fail|internal processing failed|Check singleton|InstallBundle finished|sceneboard' | tail -n 100 | cut -c1-270""",
                'install_services':"""ps | grep -Ei 'installd|installs|accountmgr|foundation|render_service'; tr '<' '\\n' </tmp/run/kmsg | grep -Ei 'installd|\\binstalls\\b' | tail -n 35 | cut -c1-240""",
                'user_install_events':"""timeout 40 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -z 120 -e 'GetOsAccountType|Check singleton|userId .*invalid|ActivateOsAccount|CreateOsAccount|sceneboard|settingsdata' | tail -n 80 | cut -c1-300""",
                'boot_milestones':"""tr '<' '\\n' </tmp/run/kmsg | grep -E 'SA:(401|550|200|5003)( |$)|bootevent\\.(bms|account|launcher|wms|renderservice|boot\\.completed)' | tail -n 70 | cut -c1-250""",
                'account_paths':"""for d in /tmp/hmroot/data/service/el1/public/account /tmp/hmroot/data/service/el1/public/account/osAccount /tmp/hmroot/data/service/el2/100 /tmp/hmroot/data/app/el1/100 /tmp/hmroot/data/app/el2/100; do ls -ldn "$d"; done""",
                'restart_context':r"""tr '<' '\n' </tmp/run/kmsg | grep -E -B 25 -A 12 'Child process (render_service|foundation)\(' | head -n 120 | cut -c1-220""",
                'rs_fault':"""grep -iE 'render_service|watchdog|vulkan|swiftshader|EGL|foundation' /tmp/init.log /tmp/run/rt.log | tail -n 80 | cut -c1-250""",
                'rs_hilog':"""timeout 45 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -x 2>&1 | grep -iE 'render_service/|RSMain|RSRender|RSInit|RSSystem|RenderService' | tail -n 90 | cut -c1-280""",
                'render_early':"""grep -Ei 'render_service/|kill.*foundation' /tmp/bms-init.log | tail -n 60""",
                'service_policy':"""for f in /tmp/hmroot/system/etc/init/*foundation*.cfg /tmp/hmroot/system/etc/init/*render_service*.cfg; do echo "$f"; grep -iE 'onrestart|restart |critical|timeout|start |stop |foundation|render_service' "$f" | head -n 35; done""",
                'service_signals':"""grep '^WMSIG ' /tmp/run/rt.log | tail -n 50; grep -E 'foundation|render_service|sa_main' /sys/kernel/tracing/instances/winmony/trace | tail -n 50""",
                'foundation_exit':"""tr '<' '\\n' < /tmp/run/kmsg | grep -Ei 'foundation|render_service' | grep -Ei 'exit|died|signal|timeout|restart|kill|watchdog|crash' | tail -n 45 | cut -c1-300""",
                'bms_recent_calls':"""grep '^WMFS ' /tmp/run/rt.log | tail -n 100""",
                'profile_stat':f'ls -ldn /tmp/hmroot/data/service/el1/public/profiles; timeout 15 /mnt/{binary if trace else "msh-spm-bootstrap"} /tmp/hmroot /system/bin/toybox toybox ls -ldn /data/service/el1/public/profiles',
                'bms_access':"""ls -ldn /tmp/hmroot/data/service/el1/public/profiles /tmp/hmroot/data/service/el1/public/bms*; grep '^WMFS ' /tmp/run/rt.log | head -n 100""",
                'bms_denials':"""grep '^WMFS ' /tmp/run/rt.log | grep -E 'rc=-(1|13|30|28|5|11|37)$' | tail -n 80""",
                'bms_profile_calls':"""grep '^WMFS .*scope=profiles' /tmp/run/rt.log | tail -n 60""",
                'bms_early':'wc -c /tmp/bms*.log; cat /tmp/bms-monitor.log; head -n 100 /tmp/bms-init.log',
                'bms_first_errors':"""grep -iE 'foundation/|bmsdb' /tmp/bms-init.log | grep -iE ' [EWF] |fail|error|rebuild|createTable' | head -n 110""",
                'bms_progress':"""grep -iE 'foundation/|bmsdb' /tmp/bms-init.log | tail -n 60""",
                'status':'ps | grep -Ei "foundation|render_service|launcher|sceneboard|appspawn|samgr|hdf" ; cat /tmp/actual-display-bridge.log | tail -n 12',
                'render_logs':'timeout 10 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -x 2>&1 | grep -i "render_service/" | tail -n 80 | cut -c1-400',
                'foundation_logs':'timeout 10 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -x 2>&1 | grep -iE "foundation/|BundleMgr|launcher|sceneboard|WindowManager|AbilityManager" | tail -n 80 | cut -c1-400',
                'bundles':'timeout 10 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/bm bm dump -a 2>&1 | grep -iE "launcher|scene|failed|error|bundle" | tail -n 80 | cut -c1-400',
                'abilities':'timeout 10 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/aa aa dump -a 2>&1 | tail -n 80 | cut -c1-400',
                'launcher_files':'find /tmp/hmroot/system /tmp/hmroot/sys_prod /tmp/hmroot/chip_prod -maxdepth 6 -iname "*launcher*" 2>/dev/null | head -n 80',
                'sceneboard_manifest':'unzip -l /tmp/hmroot/system/app/SceneBoard/SceneBoard.hap | grep -E "module.json|pack.info|config.json" ; unzip -p /tmp/hmroot/system/app/SceneBoard/SceneBoard.hap module.json | head -c 18000',
                'base_services':'ps | grep -Ei "foundation|bundle|ability|samgr|appspawn|sceneboard|render" ; timeout 10 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hidumper hidumper -ls 2>&1 | head -n 80',
                'bms_db_schema':'echo WINMONY_BMS_READONLY_DB; for d in /tmp/hmroot/data/service/el1/public/bms/bundle_manager_service/bmsdb.db /tmp/hmroot/data/service/el1/public/bms/bundle_manager_service/bmsdb_slave.db; do ls -l "$d" "$d-wal" "$d-shm"; od -An -tx1 -N16 "$d"; if command -v sqlite3 >/dev/null; then sqlite3 -readonly "$d" "PRAGMA user_version; SELECT name FROM sqlite_master WHERE type=char(116,97,98,108,101) ORDER BY name;"; fi; done',
                'bms_schema_errors':'timeout 45 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -z 500 -e "CREATE TABLE|CreateTable|OnCreate|OnUpgrade|no such table|BMSInstaller|bundle_mgr_service|RdbStore|SqliteStatement|BMS:" 2>&1 | tail -n 180 | cut -c1-400',
                'bms_start_receipts':'tr "<" "\\n" < /tmp/run/kmsg | grep -iE "foundation SA:401|SA:401|SA:550|foundation.*init|BMS|BundleMgr|bundle_mgr_service" | tail -n 120 | cut -c1-380',
                'bms_logs':'timeout 12 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -x 2>&1 | grep -iE "BMS:|BundleMgr|BundleManager|BundleScan|ScanBundle|AbilityManager" | tail -n 120 | cut -c1-380',
                'data_tree':'ls -ld /tmp/hmroot/data /tmp/hmroot/data/service /tmp/hmroot/data/service/el1 /tmp/hmroot/data/service/el1/public /tmp/hmroot/data/service/el1/public/bms /tmp/hmroot/data/service/el1/public/bms/bundle_manager_service ; df -m /tmp/hmroot/data ; find /tmp/hmroot/data/service/el1/public/bms -maxdepth 2 -type f 2>/dev/null | head -n 25',
                 'huks_key_test':'timeout 40 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/winmony-huks-probe winmony-huks-probe',
                'huks_de_key_test':'timeout 45 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/winmony-huks-probe winmony-huks-probe --de',
                'huks_storage':'echo WINMONY_REAL_STORE_METADATA; for d in data/service/el1/public/huks_service data/service/el1/public/huks_service/maindata data/service/el1/public/huks_service/bakdata data/data/huks_service data/data/huks_service/maindata data/service/el2 data/service/el2/0 data/service/el2/100 data/service/el3 data/.winmony-software-chip dev/msh_tee; do ls -ld "/tmp/hmroot/$d" 2>&1; done; echo WINMONY_STORE_DIR_COUNT; find /tmp/hmroot/data/service/el1/public/huks_service -maxdepth 4 -type d 2>/dev/null | wc -l; echo WINMONY_STORE_FILE_COUNT; find /tmp/hmroot/data/service/el1/public/huks_service -type f 2>/dev/null | wc -l; df -m /tmp/hmroot/data; echo WINMONY_ORIGINAL_TOYBOX_STORE; timeout 15 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/toybox toybox ls -ld /data/service/el1/public/huks_service /data/service/el1/public/huks_service/maindata /data/service/el1/public/huks_service/bakdata /data/service/el2 /dev/msh_tee 2>&1',
                'account_start':'timeout 15 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/param param set ohos.ctl.start accountmgr',
                'account_config':'grep -E "name|path|uid|gid|start-mode|bootevent|permission" /tmp/hmroot/system/etc/init/accountmgr.cfg | head -n 100; ls /tmp/hmroot/system/etc/init | grep -Ei "storage|useriam|huks|account|mount"',
                'storage_services':'ps | grep -Ei "storage|vold|account|useriam|huks|samgr"; for k in bootevent.huksService.ready bootevent.useriam.fwkready bootevent.account.ready bootevent.renderservice.ready; do echo KEY=$k; timeout 6 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/param param get "$k" 2>&1 | tail -n 3; done',
                'kernel_oom':'dmesg | grep -Ei "out of memory|oom.kill|killed process|page allocation failure|segfault|ext4-fs error|fscrypt" | tail -n 60; free -m; cat /proc/swaps',
                'huks_log_help':'timeout 15 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -h 2>&1 | head -n 120',
                'storage_kernel_log':'tr "<" "\\n" < /tmp/run/kmsg | grep -iE "storage|fscrypt|mount|accountmgr|huks_service|SA:3510" | tail -n 100 | cut -c1-300',
                'huks_logs_targeted':'timeout 25 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -z 180 -e "HUKS|Hks|huks_service" 2>&1 | tail -n 100 | cut -c1-320',
                'account_logs_targeted':'timeout 25 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -z 180 -e "AccountMgr|accountmgr|OsAccount|LocalAccount|StorageManager|StorageDaemon" 2>&1 | tail -n 100 | cut -c1-320',
                'useriam_logs_targeted':'timeout 25 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -z 180 -e "UserAuth|UserIdm|PinAuth|useriam|PIN_AUTH|USER_AUTH" 2>&1 | tail -n 100 | cut -c1-320',
                'path_metadata':'for d in data/storage data/storage/el1 data/storage/el1/bundle data/storage/el2 data/storage/el2/base data/storage/el2/database data/service/el2/0 data/service/el2/100; do ls -ld "/tmp/hmroot/$d" 2>&1; done; echo WINMONY_BLOCK_FS_FEATURES; ls /sys/fs/ext4/features 2>/dev/null; echo WINMONY_FSCRYPT_KERNEL; test -e /sys/fs/ext4/features/encryption && cat /sys/fs/ext4/features/encryption || true',
                'disk_fscrypt_feature':'echo WINMONY_VIRTUAL_FS_FEATURE_INCOMPAT_HEX; od -An -tx4 -j1120 -N4 /dev/vdh; echo WINMONY_VIRTUAL_FS_FEATURE_RO_COMPAT_HEX; od -An -tx4 -j1124 -N4 /dev/vdh',
                'huks_logs_exact':'timeout 30 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -z 80 -e "HUKS|Hks|huks_service" 2>&1 | tail -n 80 | cut -c1-320',
                'account_logs_exact':'timeout 30 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -z 100 -e "AccountMgr|accountmgr|OsAccount|LocalAccount|StorageManager|StorageDaemon|fscrypt" 2>&1 | tail -n 100 | cut -c1-320',
                'useriam_logs_exact':'timeout 30 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -z 100 -e "UserAuth|UserIdm|PinAuth|useriam|PIN_AUTH|USER_AUTH" 2>&1 | tail -n 100 | cut -c1-320',
                'huks_status':'ps | grep -Ei "huks|hks|accountmgr" ; for k in bootevent.huksService.ready bootevent.account.ready; do echo KEY=$k; timeout 6 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/param param get "$k" 2>&1 | tail -n 3; done',
                'huks_logs':'timeout 15 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -x 2>&1 | grep -iE "huks_service/|HUKS|HksInit|hks_compatibility|SA:3510|accountmgr/" | tail -n 140 | cut -c1-400',
                'huks_original_init':'grep -aiE "huks|hks_compatibility|3510|accountmgr|account.ready" /tmp/init.log | tail -n 80 | cut -c1-380; tr "<" "\\n" < /tmp/run/kmsg | grep -iE "huks|hks_compatibility|3510|accountmgr" | tail -n 50 | cut -c1-380',
                'huks_start':'timeout 15 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/param param set ohos.ctl.start huks_service',
                'account_inventory':'ls /tmp/hmroot/system/bin | grep -iE "^(acm|account|os_account|user)" ; find /tmp/hmroot/data/service/el1/public -maxdepth 1 -iname "*account*" ; ls /tmp/hmroot/system/etc/init | grep -i account ; ps | grep -Ei "account|useriam"',
                'account_help':'test -x /tmp/hmroot/system/bin/acm && timeout 15 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/acm acm --help 2>&1 | head -n 90',
                'account_dump':'test -x /tmp/hmroot/system/bin/acm && timeout 15 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/acm acm dump -a 2>&1 | head -n 90',
                'account_logs':'timeout 12 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -x 2>&1 | grep -iE "osaccount|os_account|accountmgr|account_manager|AccountService|LocalAccount|UserIdm" | tail -n 100 | cut -c1-400',
                'aa_help':'timeout 10 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/aa aa help 2>&1 | head -n 100',
                'bm_help':'timeout 10 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/bm bm help 2>&1 | head -n 100',
                'boot_params':'for k in bootevent.boot.completed bootevent.launcher.ready bootevent.renderservice.ready; do echo KEY=$k; timeout 5 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/param param get "$k" 2>&1 | tail -n 3; done',
            }
            tag=str(time.time_ns())
            (root/'live-guest-session.json').write_text(json.dumps({'run':tag,'qmp_port':qmp_port,'qemu_pid':proc.pid,'active':True,'trace_bms':trace,'profile_owner':options.profile_owner}),encoding='utf-8')
            last_id=None;until=time.monotonic()+60*options.minutes;next_sample=0
            try:
                while proc.poll() is None and time.monotonic()<until and not serial_broken:
                    if request_file.exists():
                        try:
                            req=json.loads(request_file.read_text(encoding='utf-8-sig'))
                            if req.get('run')==tag and req.get('id')!=last_id:
                                last_id=req['id']; action=req.get('action')
                                if action=='stop':break
                                command=available.get(action)
                                if trace and action=='bms_trace_page':
                                    page=req.get('page')
                                    if type(page) is int and 0<=page<256:
                                        command=f'dd if=/tmp/bms-init.log bs=16384 skip={page} count=1 2>/dev/null | base64'
                                if action=='bundle':
                                    bundle=req.get('bundle','')
                                    if re.fullmatch(r'[A-Za-z][A-Za-z0-9_.]{2,127}',bundle) and re.search(r'launcher|scene|desktop',bundle,re.I):
                                        command='timeout 15 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/bm bm dump -n '+bundle+' 2>&1 | head -n 120'
                                if action in ('account_create','account_switch'):
                                    args2=req.get('args',[])
                                    if req.get('confirmed_from_help') is True and isinstance(args2,list) and 0<len(args2)<=6 and all(isinstance(x,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,32}',x) for x in args2):
                                        sub='create' if action=='account_create' else 'switch'
                                        # The only permitted guest account name is a local test account, and
                                        # the caller must supply actual documented flag syntax.
                                        if (sub=='create' and 'Winmony' in args2) or (sub=='switch' and any(x.isdigit() and 100<=int(x)<=9999 for x in args2)):
                                            command='timeout 25 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/acm acm '+sub+' '+' '.join(args2)
                                if action=='install_confirmed_sceneboard':
                                    args2=req.get('args',[])
                                    if req.get('confirmed_from_help_and_manifest') is True and isinstance(args2,list) and len(args2)<=5 and all(isinstance(x,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,32}',x) for x in args2) and not any(x in ('-r','--force','--skip','-d','--disable') for x in args2):
                                        command='timeout 30 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/bm bm install -p /system/app/SceneBoard '+ ' '.join(args2)
                                if action=='launch_confirmed':
                                    # Requires caller's verified original launcher package and exported ability.
                                    bundle=req.get('bundle','');ability=req.get('ability','')
                                    if req.get('confirmed_from_original_manifest') is True and re.fullmatch(r'[A-Za-z][A-Za-z0-9_.]{2,127}',bundle) and re.search(r'launcher|scene|desktop',bundle,re.I) and re.fullmatch(r'[A-Za-z][A-Za-z0-9_.$]{1,127}',ability):
                                        command='timeout 15 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/aa aa start -b '+bundle+' -a '+ability
                                result={'id':last_id,'action':action,'run':tag}
                                if command:
                                    result['rc'], result['out']=cmd(command,45)
                                    result['out']=result['out'][-30000:]
                                else:result['error']='Unsupported or unverified guest action'
                                receipt_file.write_text(json.dumps(result,ensure_ascii=False),encoding='utf-8')
                        except Exception as e:print('WINMONY_LIVE_REQUEST_ERROR',str(e)[:200],flush=True)
                    if time.monotonic()>next_sample:
                        next_sample=time.monotonic()+75
                        try:
                            rc,sample=cmd(available['status'],25)
                            (root/'live-guest-status.txt').write_text(sample[-8000:],encoding='utf-8')
                        except Exception as e:print('WINMONY_LIVE_STATUS_ERROR',str(e)[:200],flush=True)
                    time.sleep(2)
            finally:
                (root/'live-guest-session.json').write_text(json.dumps({'run':tag,'qmp_port':qmp_port,'qemu_pid':proc.pid,'active':False}),encoding='utf-8')
            send('poweroff')
            try:proc.wait(timeout=45)
            except subprocess.TimeoutExpired:print('ISOLATED_GUEST_SHUTDOWN_TIMEOUT',flush=True)
        except Exception as e:
            print('PC_FILESYSTEM_PROBE_BLOCKED',str(e),flush=True);workflow.event('graphics','in_progress',f'系统服务探测：{str(e)[:250]}')
        finally:
            if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
    print('PC_READONLY_MOUNTS',mount_ok,'SERVICES_FULLY_VERIFIED',services_ok,flush=True)
    return 0 if mount_ok else 2
if __name__=='__main__':raise SystemExit(main())
