"""Read-only PC firmware filesystems and unmodified, harmless toybox CLI probe."""
from __future__ import annotations
import argparse, json, os, pathlib, queue, re, subprocess, threading, time, sys, socket
from serial_receipt import tagged_command, completed_receipt
from qmp_capture import capture_qmp_screenshot
from storage_only_plan import storage_only_plan,native_display_plan
from mesa_software_plan import prepare_mesa_software,mesa_stage_plan
from bms_trace_plan import trace_bms_plan, READ_ONLY_ACTIONS
from software_provision_plan import complete_provision_plan
from checkpoint_restore import verified_checkpoint,sha256_file
from pin_host_overlay import prepare_verified_pin_overlay, pin_host_plan
from verified_fscrypt_plan import prepare_verified_fscrypt, verified_fscrypt_plan
BASE=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(BASE))
import workflow
from partition_paths import configured_overflow, verify_image_path
from local_config import LocalConfig, ANSI
def main():
    sys.stdout.reconfigure(errors='backslashreplace')
    ap=argparse.ArgumentParser(description='Run against a separately verified encrypted Winmony guest disk')
    ap.add_argument('--data-disk', required=True, type=pathlib.Path)
    ap.add_argument('--restore-checkpoint-sha256', help='Explicit SHA256 of a private completed BMS checkpoint; require temporary overlay and preserve existing keys')
    ap.add_argument('--storage-only', action='store_true', help='Run original storage/HUKS/account diagnostics without graphics integration or desktop claims')
    ap.add_argument('--trace-bms',action='store_true',help='Run original init with read-only tracing and a temporary QEMU data write layer; do not change the persistent data disk')
    ap.add_argument('--memory-mib',type=int,help='Explicit guest memory while preserving host reserve')
    ap.add_argument('--vcpus',type=int,help='Explicit TCG CPU count while preserving host reserve')
    ap.add_argument('--provision-complete',action='store_true',help='Only in a fresh independent temporary snapshot, use the tested complete local software instance recipe')
    ap.add_argument('--upstream-pin-host-receipt',type=pathlib.Path,help='Apply the verified upstream bare PIN host correction only to a temporary snapshot')
    ap.add_argument('--snapshot-temp-dir',type=pathlib.Path,help='Dedicated overflow snapshot temp directory, not the persistent data disk')
    ap.add_argument('--storage-trace',action='store_true',help='Read-only storage path category and fscrypt ioctl result observation in a temporary snapshot')
    ap.add_argument('--account-owner-trace',action='store_true',help='Experimental upstream directory ownership metadata in a temporary snapshot')
    ap.add_argument("--original-fscrypt-config",nargs=3,type=pathlib.Path,metavar=("FSTAB_RECEIPT","STORAGE_CFG_RECEIPT","V1_TEST_LOG"),help="Enable real original encryption policy in an isolated v1-verified snapshot")
    ap.add_argument("--original-fscrypt-early",action="store_true",help="Use original pre-init job to configure verified encryption before storage start")
    ap.add_argument("--native-display",action="store_true",help="Use real virtual display/input bridge and retain original firmware Vulkan, no external reference")
    ap.add_argument("--profile-owner",action="store_true",help="Use main original directory owner metadata candidate in an isolated BMS snapshot")
    ap.add_argument("--installs-cwd",action="store_true",help="Select the separate SA 511 working directory candidate with explicit SHA and restore")
    ap.add_argument("--bms-install-path-trace-sha256",help="Select the explicitly staged SHA256-verified profile-owner runtime with fixed BMS installation path observation")
    ap.add_argument("--account-db-trace-sha256",help="Select the explicitly staged and SHA256-verified original profile-owner account DB diagnostic runtime")
    ap.add_argument("--minutes",type=int,default=30,help="Observe original guest services for 1 to 120 minutes")
    ap.add_argument("--render-fault-trace",action="store_true",help="Observe the first real original RenderService fatal signal and re-deliver it unchanged")
    ap.add_argument('--mesa-software-display',type=pathlib.Path,help='Use independently verified real Mesa software native-buffer path in isolated original display snapshot')
    cli=ap.parse_args()
    if cli.installs_cwd and not cli.bms_install_path_trace_sha256:raise RuntimeError("Working directory candidate requires SHA-verified BMS restore")
    if cli.account_db_trace_sha256 and cli.bms_install_path_trace_sha256:raise RuntimeError("Choose exactly one optional runtime candidate")
    if (cli.account_db_trace_sha256 or cli.bms_install_path_trace_sha256) and not(cli.restore_checkpoint_sha256 and cli.profile_owner):raise RuntimeError("Diagnostic runtime candidate requires explicit checkpoint restore")
    if cli.restore_checkpoint_sha256 and not(cli.trace_bms and cli.profile_owner and cli.native_display and cli.provision_complete and cli.mesa_software_display and cli.snapshot_temp_dir):raise RuntimeError('Checkpoint restore requires the verified original Mesa BMS snapshot route')
    if cli.mesa_software_display and not(cli.native_display and cli.trace_bms and cli.profile_owner and cli.provision_complete):raise RuntimeError('Mesa uses exact isolated original BMS route')
    if cli.render_fault_trace and not(cli.native_display and cli.trace_bms and cli.profile_owner and cli.provision_complete):raise RuntimeError("Render fault observation requires explicit isolated main native display comparison")
    if not 1<=cli.minutes<=120:raise RuntimeError("Observation duration outside safe range")
    if cli.native_display and (cli.storage_only or not cli.trace_bms):raise RuntimeError("Native display uses isolated non-storage-only trace")
    if cli.profile_owner and (not cli.trace_bms or cli.storage_trace or cli.account_owner_trace):raise RuntimeError("Profile-owner uses exact main BMS diagnostic candidate alone")
    if cli.original_fscrypt_early and not cli.original_fscrypt_config:raise RuntimeError("Early phase needs exact verified original encryption configuration")
    if cli.original_fscrypt_config and not(cli.trace_bms and cli.storage_trace and cli.storage_only and cli.provision_complete):raise RuntimeError("Original encryption config requires explicit new isolated storage snapshot")
    if cli.account_owner_trace and not(cli.trace_bms and cli.storage_trace):raise RuntimeError('Account owner comparison requires trace-storage snapshot')
    if cli.storage_trace and not cli.trace_bms:raise RuntimeError('Storage trace requires temporary snapshot')
    if (cli.upstream_pin_host_receipt or cli.snapshot_temp_dir) and not cli.trace_bms:raise RuntimeError('Diagnostic overlay requires a temporary snapshot')
    if cli.provision_complete and not cli.trace_bms:raise RuntimeError('Complete instance validation requires a temporary snapshot')
    if cli.restore_checkpoint_sha256:
        session=workflow.STATE/'live-guest-session.json'
        if session.exists() and json.loads(session.read_text(encoding='utf-8')).get('active'):raise RuntimeError('Existing original guest active; do not compete')
    cfg=LocalConfig();cfg.msh=cfg.lab/'runtime-probe'/'msh-spm-bootstrap';exe,args=cfg.command(mapped=True);root=cfg.lab/'winmony-data'/'pc'/'partitions'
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
        name=x['name'];p=verify_image_path(root,x,configured_overflow())
        if name not in allowed:raise RuntimeError('Unsafe image mapping')
        with p.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=x['sha256']:raise RuntimeError('Partition SHA256 changed: '+name)
        mode=x.get('filesystem')
        if mode not in ('erofs','ext4'):raise RuntimeError('Unrecognized filesystem')
        args+=['-drive',f'if=none,id=part{i},format=raw,readonly=on,file={p}','-device',f'virtio-blk-pci,drive=part{i}']
    data_disk=cli.data_disk.resolve(strict=True)
    if cli.restore_checkpoint_sha256:
        data_disk=verified_checkpoint(cli.data_disk,cli.snapshot_temp_dir,{pathlib.Path(x).resolve().parent for x in configured_overflow().values()},cli.restore_checkpoint_sha256)
    elif data_disk.parent!=root.parent.resolve() or ',' in str(data_disk) or not re.fullmatch(r'winmony-desktop-data-fscrypt-[0-9a-f]{12}\.qcow2', data_disk.name):raise RuntimeError('Expected separately created encrypted virtual data disk; never mount the original')
    if len(images)>23: raise RuntimeError('Unexpected device count')
    qi=json.loads(subprocess.check_output([str(cfg.qemu/'bin'/'qemu-img.exe'),'info','--output=json',str(data_disk)],env={**os.environ,'PATH':str(cfg.qemu/'bin')+os.pathsep+os.environ.get('PATH','')},text=True))
    if qi.get('format')!='qcow2' or qi.get('virtual-size')!=16*1024**3 or qi.get('backing-filename'):raise RuntimeError('Unexpected data disk format')
    if cli.restore_checkpoint_sha256:
        subprocess.run([str(cfg.qemu/'bin'/'qemu-img.exe'),'check','-q',str(data_disk)],env={**os.environ,'PATH':str(cfg.qemu/'bin')+os.pathsep+os.environ.get('PATH','')},check=True)
        print('WINMONY_PRIVATE_CHECKPOINT_SHA_AND_QCOW2_VERIFIED',flush=True)
    if cli.account_db_trace_sha256 or cli.bms_install_path_trace_sha256:
        candidate_sha256=cli.bms_install_path_trace_sha256 or cli.account_db_trace_sha256
        candidate_name='msh-bms-owner-installs-cwd' if cli.installs_cwd else 'msh-bms-owner-bms-path' if cli.bms_install_path_trace_sha256 else 'msh-bms-owner-account-db'
        trace_runtime=cfg.lab/'runtime-probe'/candidate_name
        if (not re.fullmatch(r'[0-9a-f]{64}',candidate_sha256) or not trace_runtime.is_file() or trace_runtime.resolve(strict=True)!=trace_runtime or sha256_file(trace_runtime)!=candidate_sha256):raise RuntimeError('Unverified diagnostic runtime candidate')
    if cli.trace_bms and not (cfg.lab/'runtime-probe'/('msh-account-owner' if cli.account_owner_trace else 'msh-storage-trace' if cli.storage_trace else 'msh-bms-owner' if cli.profile_owner else 'msh-bms-trace')).is_file():raise RuntimeError('Build diagnostic runtime first')
    snapshot=',snapshot=on' if cli.trace_bms else ''
    args+=['-drive',f'if=none,id=winmonydata,format=qcow2,file={data_disk}{snapshot}','-device','virtio-blk-pci,drive=winmonydata,serial=WINMONYDATA']
    data_dev='/dev/vd'+chr(ord('b')+len(images))
    if cli.mesa_software_display:
        mesa_pkg=prepare_mesa_software(cfg.lab,cli.mesa_software_display)
        if len(images)>22 or ',' in str(mesa_pkg):raise RuntimeError('Unexpected Mesa package mapping')
        mesa_dev='/dev/vd'+chr(ord('c')+len(images))
        args+=['-drive',f'if=none,id=wmmesa,format=raw,readonly=on,file=fat:{mesa_pkg.as_posix()}','-device','virtio-blk-pci,drive=wmmesa,serial=WMMESA']

    args+=['-device','virtio-gpu-pci','-device','virtio-keyboard-pci','-device','virtio-mouse-pci'];
    with socket.socket() as reserve:reserve.bind(('127.0.0.1',0));qmp_port=reserve.getsockname()[1]
    args+=['-qmp',f'tcp:127.0.0.1:{qmp_port},server=on,wait=off','-name','HarmonyOS PC1 - actual guest'];args[args.index('-cpu')+1]='cortex-a76';host=__import__('host_resources').discover();hostfree=host.available_mib; guest_mem=cli.memory_mib if cli.memory_mib is not None else (2304 if hostfree>=4608 else 1792 if hostfree>=3000 else 1536); guest_cpus=cli.vcpus if cli.vcpus is not None else 4; assert 1024<=guest_mem<=min(8192,host.memory_mib//2,hostfree-2048), 'Guest memory exceeds host reserve'; assert 1<=guest_cpus<=min(8,max(1,host.logical_cpus-2)), 'Guest vCPU count exceeds host reserve'; args[args.index('-m')+1]=str(guest_mem); args[args.index('-accel')+1]='tcg,thread=multi,tb-size=128' if hostfree<3000 else 'tcg,thread=multi,tb-size=256'; print('WINMONY_HOSTFREE_MIB',hostfree,'GUEST_MIB',guest_mem,'GUEST_VCPUS',guest_cpus,flush=True);args[args.index('-smp')+1]=str(guest_cpus);env=os.environ.copy();env['PATH']=str(cfg.qemu/'bin')+os.pathsep+env.get('PATH','');env['TEMP']=str(cfg.temp);env['TMP']=str(cfg.temp)
    workflow.event('services','in_progress','六个 PC 分区镜像SHA已验证，启动离线客体进行只读挂载')
    model=record['model'];assert re.fullmatch(r'[A-Z0-9-]{3,24}',model), 'invalid firmware model'
    script=cfg.lab/'runtime-probe'/('pc-live-droidmony-receipt-trace-probe.sh' if cli.trace_bms else 'pc-live-droidmony-receipt-probe.sh'); lines=['#!/bin/sh','set -e','mkdir -p /tmp/parts /tmp/hmroot']
    for i,x in enumerate(images):
        name=x['name'];dev='/dev/vd'+chr(ord('b')+i);part='/tmp/parts/'+name;opts='ro,noload' if x['filesystem']=='ext4' else 'ro'
        lines += [f'mkdir -p {part} /tmp/hmroot/{name}',f'mount -t {x["filesystem"]} -o {opts} {dev} {part}',f'if [ -d {part}/{name} ]; then mount --bind {part}/{name} /tmp/hmroot/{name}; else mount --bind {part} /tmp/hmroot/{name}; fi',f'echo WINMONY_MOUNT_OK={name}']
    lines += [
        'mkdir -p /tmp/hmroot/data /tmp/winiso',
        f'test -b {data_dev}',
        f'TEST_SERIAL=$(cat /sys/block/{data_dev.split("/")[-1]}/serial 2>/dev/null || cat /sys/block/{data_dev.split("/")[-1]}/device/serial 2>/dev/null || true)',
        'test "$TEST_SERIAL" = WINMONYDATA',
        f'test "$(cat /sys/block/{data_dev.split("/")[-1]}/size)" = 33554432',
        f'blkid {data_dev} | grep -q \'TYPE="ext4"\'',
        f'feature=$(od -An -tu4 -j1120 -N4 {data_dev}); test $((feature & 65536)) -ne 0',
        f'blkid {data_dev} | grep -q WINMONYDATA',
        f'mount -t ext4 -o rw,noatime {data_dev} /tmp/hmroot/data',
        f'test "$(awk \'$2 == "/tmp/hmroot/data" {{ print $1 }}\' /proc/mounts)" = {data_dev}',
        'df -m /tmp/hmroot/data',
        'test -f /tmp/hmroot/data/.winmony-fscrypt-verified',
        'test -f /tmp/hmroot/data/.winmony-data-volume','echo WINMONY_PERSISTENT_DATA_DISK_MOUNTED','if modprobe zram 2>/dev/null && [ -b /dev/zram0 ] && [ -w /sys/block/zram0/disksize ]; then if [ "$(cat /sys/block/zram0/disksize)" = 0 ]; then echo lz4 > /sys/block/zram0/comp_algorithm 2>/dev/null || true; echo 402653184 > /sys/block/zram0/disksize; mkswap /dev/zram0 >/dev/null 2>&1 && swapon /dev/zram0 || true; fi; fi; cat /proc/swaps; echo WINMONY_GUEST_RAM_PROBE',
    ]
    lines += ['cd /tmp/hmroot','ln -s system/lib lib; ln -s system/bin bin; ln -s system/etc etc; ln -s system/usr usr; ln -s system/bin/init init; ln -s vendor chipset','mkdir -p /tmp/run data/log/hilog data/log/dict dev/unix/socket dev/__parameters__ dev/memcg dev/cpuset dev/cpuctl log mnt/sandbox storage config tmp sys proc updater eng_system eng_chipset module_update','mkdir -p .fake/proc', 'echo WINMONY_FIRMWARE_VARIANTS', 'ls -1 sys_prod/variant/hw_oem || true', f'model={model}', 'test -d sys_prod/variant/hw_oem/"$model" && profile="devmodel=$model certifiedModel=$model" || profile=""', 'test -d cust/hw/cn && country=vendorcountry=hw/cn || country=""', 'printf \"%s\\n\" \"ohos.boot.hardware=msh ohos.boot.mode=normal ohos.boot.sn=0 oemmode=normal $profile $country quiet\" > .fake/proc/cmdline', 'echo WINMONY_PROFILE_INPUT', 'cat .fake/proc/cmdline','modprobe overlay || true','mkdir -p /tmp/winmony-overlay/vendor/upper /tmp/winmony-overlay/vendor/work /tmp/winmony-overlay/vendor/merged','mount -t overlay overlay -o lowerdir=/tmp/hmroot/vendor,upperdir=/tmp/winmony-overlay/vendor/upper,workdir=/tmp/winmony-overlay/vendor/work /tmp/winmony-overlay/vendor/merged','test -d /tmp/winmony-overlay/vendor/merged/etc','printf \"%s\\n\" \"# Virtual guest partitions already mounted read-only by Winmony\" \"/dev/msh/misc /misc none none nofail\" > /tmp/winmony-overlay/vendor/merged/etc/fstab.msh','mount --bind /tmp/winmony-overlay/vendor/merged /tmp/hmroot/vendor','echo WINMONY_FSTAB_READY','cat vendor/etc/fstab.msh','mkdir -p /tmp/winmony-overlay/system/upper /tmp/winmony-overlay/system/work /tmp/winmony-overlay/system/merged','mount -t overlay overlay -o lowerdir=/tmp/hmroot/system,upperdir=/tmp/winmony-overlay/system/upper,workdir=/tmp/winmony-overlay/system/work /tmp/winmony-overlay/system/merged','/mnt/libc-stubgen /tmp/hmroot/system/lib/ld-musl-aarch64.so.1 /tmp/winmony-libc-patched /tmp/winmony-libc-stubs','cp /tmp/winmony-libc-patched /tmp/winmony-overlay/system/merged/lib/ld-musl-aarch64.so.1','cp /tmp/winmony-libc-stubs /tmp/winmony-overlay/system/merged/lib/ld-musl-aarch64.so.1.stubs','mount --bind /tmp/winmony-overlay/system/merged /tmp/hmroot/system','echo WINMONY_DIRECT_STUBS_READY','mkdir -p /tmp/hmroot/dev/pids /sys/fs/cgroup','test -f /sys/fs/cgroup/cgroup.procs || mount -t cgroup2 none /sys/fs/cgroup','mkdir -p /sys/fs/cgroup/winmony-guest','mount --bind /sys/fs/cgroup/winmony-guest /tmp/hmroot/dev/pids','test -f /tmp/hmroot/dev/pids/cgroup.procs','echo WINMONY_REAL_GUEST_CGROUP_READY','echo WINMONY_GUEST_CPU_FEATURES','grep -m 1 Features /proc/cpuinfo || true','modprobe virtio_gpu || true','test -c /dev/fb0','echo WINMONY_DISPLAY_SYNTHETIC_SELFTEST_BEGIN','timeout 15 /mnt/guest-display-bridge --self-test','echo WINMONY_DISPLAY_SYNTHETIC_SELFTEST_END','w=$(cat /sys/class/graphics/fb0/stride); h=$(cut -d, -f2 /sys/class/graphics/fb0/virtual_size); dd if=/dev/zero of=/dev/fb0 bs=$w count=$h 2>/dev/null','test -f vendor/lib64/libdisplay_composer_vdi_impl.z.so','test -f vendor/lib64/passthrough/indirect/libdisplay_buffer_vdi_impl.z.so','cp /mnt/libdisplay_composer_vdi_impl.z.so vendor/lib64/libdisplay_composer_vdi_impl.z.so','cp /mnt/libdisplay_buffer_vdi_impl.z.so vendor/lib64/passthrough/indirect/libdisplay_buffer_vdi_impl.z.so','echo WINMONY_ACTUAL_VDI_OVERLAY_READY','echo WINMONY_DROIDMONY_REAL_SOFTWARE_CHIP_BEGIN','test -f vendor/lib64/passthrough/indirect/libhuks_ca_hdi.z.so','test -f vendor/lib64/libpin_auth_interface_service_3.0.z.so','test -f vendor/lib64/libuser_auth_interface_service_4.1.z.so','if [ ! -d data/.winmony-software-chip ]; then if find data/service/el1/public/huks_service data/data/huks_service -type f 2>/dev/null | grep -q .; then echo WINMONY_OLD_KEYSTORE_PRESENT_DO_NOT_REPLACE; exit 21; fi; (umask 077; mkdir -p data/.winmony-software-chip/huks data/.winmony-software-chip/user_auth data/.winmony-software-chip/pin_auth; dd if=/dev/urandom of=data/.winmony-software-chip/huks/root bs=32 count=1 2>/dev/null; dd if=/dev/urandom of=data/.winmony-software-chip/huks/token bs=64 count=1 2>/dev/null; cp data/.winmony-software-chip/huks/token data/.winmony-software-chip/user_auth/token; printf "Winmony isolated software chip, no Huawei hardware identity\\n" > data/.winmony-software-chip/provenance); fi','test "$(wc -c < data/.winmony-software-chip/huks/root)" = 32; test "$(wc -c < data/.winmony-software-chip/huks/token)" = 64; cmp -s data/.winmony-software-chip/huks/token data/.winmony-software-chip/user_auth/token','test -f data/.winmony-software-chip/provenance; chmod 0700 data/.winmony-software-chip data/.winmony-software-chip/huks data/.winmony-software-chip/user_auth data/.winmony-software-chip/pin_auth; chmod 0600 data/.winmony-software-chip/huks/root data/.winmony-software-chip/huks/token data/.winmony-software-chip/user_auth/token','mkdir -p dev/msh_tee; mount --bind data/.winmony-software-chip dev/msh_tee; mount -o remount,bind,ro dev/msh_tee','cp /mnt/droidmony-libhuks_ca_hdi.z.so vendor/lib64/passthrough/indirect/libhuks_ca_hdi.z.so','cp /mnt/droidmony-libpin_auth_interface_service_3.0.z.so vendor/lib64/libpin_auth_interface_service_3.0.z.so','cp /mnt/droidmony-libuser_auth_interface_service_4.1.z.so vendor/lib64/libuser_auth_interface_service_4.1.z.so','if [ ! -e system/bin/hks_compatibility_bin ]; then cp /mnt/public-ohos-hks_compatibility_bin system/bin/hks_compatibility_bin; chmod 0755 system/bin/hks_compatibility_bin; fi','cp /mnt/guest-huks-ndk-probe-v2 system/bin/winmony-huks-probe; chmod 0755 system/bin/winmony-huks-probe','echo WINMONY_DROIDMONY_REAL_SOFTWARE_CHIP_INSTALLED_NO_HARDWARE_ATTESTATION','echo WINMONY_PREPARE_ONLY_EMPTY_STORAGE_MOUNTPOINT_PARENTS','for d in data/storage data/storage/el1 data/storage/el2; do if [ ! -e "$d" ]; then mkdir -m 0711 "$d"; echo WINMONY_EMPTY_STORAGE_MOUNTPOINT_CREATED="$d"; else test -d "$d"; echo WINMONY_STORAGE_MOUNTPOINT_EXISTS="$d"; fi; done','ls -ld data/storage data/storage/el1 data/storage/el2','cmp -s /mnt/guest-huks-ndk-probe-v2 system/bin/winmony-huks-probe; echo WINMONY_NATIVE_DIAGNOSTIC_BINARY_V2_VERIFIED','echo WINMONY_ROOT_READY','/mnt/msh-spm-bootstrap -d /tmp/hmroot >/tmp/msh-daemon.log 2>&1 &','sleep 1','test -s /tmp/run/arena','echo WINMONY_RUNTIME_READY', 'echo WINMONY_PROFILE_READBACK', '/mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/toybox toybox cat /proc/cmdline || true','/mnt/guest-display-bridge /tmp/run/arena /dev/fb0 >/tmp/actual-display-bridge.log 2>&1 &','sleep 1','grep WINMONY_DISPLAY_BRIDGE_LISTEN /tmp/actual-display-bridge.log','modprobe virtio_input || true','/mnt/guest-input-bridge /tmp/run/arena >/tmp/input-bridge.log 2>&1 &','echo WINMONY_ORIGINAL_VDI_ABI','for v in /tmp/parts/vendor/vendor /tmp/parts/vendor; do if [ -f "$v/lib64/libdisplay_composer_vdi_impl.z.so" ]; then /mnt/guest-vdi-elf-symbols "$v/lib64/libdisplay_composer_vdi_impl.z.so" "$v/lib64/passthrough/indirect/libdisplay_buffer_vdi_impl.z.so" /tmp/hmroot/vendor/lib64/libdisplay_composer_vdi_impl.z.so || true; break; fi; done','mkdir -p vendor/lib64/passthrough system/bin','cp /mnt/libvk_swiftshader.so vendor/lib64/passthrough/libvk_swiftshader.so','cp /mnt/libvk_swiftshader.so system/lib64/libvk_swiftshader.so','cp /mnt/vulkan.winmony-trace.so vendor/lib64/passthrough/vulkan.winmony-trace.so','cp /mnt/guest-swiftshader-v12-probe system/bin/winmony-swiftshader-probe','chmod 0755 system/bin/winmony-swiftshader-probe','echo WINMONY_VK_REFERENCE_DIRECT','echo WINMONY_PREVIOUS_DIRECT_PROBE_NOT_REPEATED','test -d vendor/etc/vulkan/icd.d','mkdir -p /tmp/winmony-vulkan-icd','printf "%s\\n" \'{"file_format_version":"1.0","ICD":{"library_path":"/vendor/lib64/passthrough/libvk_swiftshader.so","api_version":"1.1.0"}}\' > /tmp/winmony-vulkan-icd/vulkan_driver_v210.json','mount --bind /tmp/winmony-vulkan-icd vendor/etc/vulkan/icd.d','echo WINMONY_DIRECT_API_LOADER_NAMED','cp /mnt/libwinmony-vulkan-external-trace.so system/lib64/libwinmony_reference_vulkan.so','echo WINMONY_PREVIOUS_REFERENCE_PROBE_NOT_REPEATED','echo WINMONY_DIRECT_API_LOADER_NAMED_VERIFIED','test -f system/lib64/libvulkan.so','if [ -L system/lib64/libvulkan.so ]; then rm system/lib64/libvulkan.so; fi','cp /mnt/libwinmony-vulkan-external-trace.so system/lib64/libvulkan.so','if [ -d system/lib64/platformsdk ] && [ -f system/lib64/platformsdk/libvulkan.so ]; then if [ -L system/lib64/platformsdk/libvulkan.so ]; then rm system/lib64/platformsdk/libvulkan.so; fi; cp /mnt/libwinmony-vulkan-external-trace.so system/lib64/platformsdk/libvulkan.so; fi','echo WINMONY_DIRECT_API_LOADER_INTEGRATION','echo WINMONY_PREVIOUS_LOADER_PROBE_NOT_REPEATED','echo WINMONY_VK_1_2_REQUEST_PROBE','echo WINMONY_PREVIOUS_VK12_PROBE_NOT_REPEATED','cp /mnt/guest-vulkan-external-native-api-probe system/bin/winmony-external-native-api-probe','chmod 0755 system/bin/winmony-external-native-api-probe','echo WINMONY_TWO_NATIVE_EXTENSIONS_PROBE','echo WINMONY_PREVIOUS_NATIVE_EXTENSIONS_PROBE_NOT_REPEATED','echo WINMONY_GRAPHICS_SETUP_REUSED_NOT_REVALIDATED','env PATH=/system/bin:/bin:/sbin /mnt/msh-spm-bootstrap 1/tmp/hmroot /system/bin/init /bin/init --second-stage 0 >/tmp/init.log 2>&1 &','echo INIT_PID=$!','sleep 10','echo WINMONY_LIVE_ORIGINAL_INIT_STARTED']
    if cli.storage_only:lines=storage_only_plan(lines)
    if cli.native_display:lines=native_display_plan(lines)
    if cli.upstream_pin_host_receipt:
        lines=pin_host_plan(lines,prepare_verified_pin_overlay(cfg.lab,cli.upstream_pin_host_receipt,record['sha256'],script.parent))
    if cli.original_fscrypt_config:
        lines=verified_fscrypt_plan(lines,prepare_verified_fscrypt(cfg.lab,*cli.original_fscrypt_config,data_disk,record["sha256"],script.parent,early=cli.original_fscrypt_early))
    if cli.render_fault_trace:
        if not (script.parent/"guest-render-fault-probe").is_file():raise RuntimeError("Build isolated render fault observer first")
        idx=[i for i,l in enumerate(lines) if l.startswith("env PATH=/system/bin:/bin:/sbin /mnt/msh-spm-bootstrap 1/tmp/hmroot")]
        if len(idx)!=1:raise RuntimeError("Expected original init boundary")
        # Before the original init, listen solely for matching original RenderService.
        lines.insert(idx[0], "timeout 300 /mnt/guest-render-fault-probe >/tmp/original-render-fault.log 2>&1 &")
    if cli.trace_bms:lines=trace_bms_plan(lines,scene_monitor=bool(cli.restore_checkpoint_sha256))
    if cli.profile_owner:
        owner_runtime="/mnt/msh-bms-owner-installs-cwd" if cli.installs_cwd else "/mnt/msh-bms-owner-bms-path" if cli.bms_install_path_trace_sha256 else "/mnt/msh-bms-owner-account-db" if cli.account_db_trace_sha256 else "/mnt/msh-bms-owner"
        lines=[line.replace("/mnt/msh-bms-trace",owner_runtime) for line in lines]
    if cli.storage_trace:lines=[line.replace('/mnt/msh-bms-trace','/mnt/msh-account-owner' if cli.account_owner_trace else '/mnt/msh-storage-trace') for line in lines]
    if cli.provision_complete:
        import shutil
        src=BASE/'compat/provision_droidmony_software_instance.sh'
        dest=script.parent/src.name
        if dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest()!=hashlib.sha256(src.read_bytes()).hexdigest():raise RuntimeError('Existing provisioning script changed')
        if not dest.exists():shutil.copy2(src,dest)
        lines=complete_provision_plan(lines,restore=bool(cli.restore_checkpoint_sha256))
    if cli.snapshot_temp_dir:
        temporary=cli.snapshot_temp_dir.resolve(strict=True)
        approved={pathlib.Path(x).resolve().parent for x in configured_overflow().values()}
        if temporary!=cli.snapshot_temp_dir or temporary.parent not in approved or temporary.name!="snapshot-temp":raise RuntimeError("Unexpected explicit snapshot temporary directory")
        import shutil
        if shutil.disk_usage(temporary).free<12*1024**3:raise RuntimeError("Snapshot temporary volume reserve")
        env["TEMP"]=env["TMP"]=env["TMPDIR"]=str(temporary)
        print("WINMONY_SNAPSHOT_TEMP_VOLUME",temporary.drive,flush=True)
    if cli.mesa_software_display:lines=mesa_stage_plan(lines,mesa_dev)
    script.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
    q=queue.Queue();proc=subprocess.Popen([exe]+args,cwd=cfg.lab,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    def reader():
        while True:
            b=os.read(proc.stdout.fileno(),4096)
            if not b:break
            q.put(b)
    threading.Thread(target=reader,daemon=True).start()
    deadline=time.monotonic()+cli.minutes*60+1800;log=workflow.STATE/('pc-live-droidmony-receipt-trace-console.log' if cli.trace_bms else 'pc-live-droidmony-receipt-console.log');prompt='localhost:~#';mount_ok=False;cli_ok=False;services_ok=False;init_probe_ok=False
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
            send(tagged_command(command,tag))
            t=""; end=min(deadline,time.monotonic()+max(timeout,105))
            while time.monotonic()<end:
                try: b=q.get(timeout=.5)
                except queue.Empty:
                    if proc.poll() is not None: break
                    continue
                out.write(b);out.flush();t=(t+ANSI.sub('',b.decode('utf-8','replace')).replace(chr(13),''))[-150000:]
                rc=completed_receipt(t,tag,prompt)
                if rc is not None:
                    return rc,t
            serial_broken=True
            # Send an interrupt only to our own isolated Alpine shell, then
            # stop issuing diagnostics until a new proven console is available.
            try: proc.stdin.write(bytes([3]));proc.stdin.flush()
            except (OSError,BrokenPipeError): pass
            raise RuntimeError("No unique guest receipt; serial marked unsafe")
        try:
            wait_for('localhost login:',90);send('root');wait_for(prompt)
            rc,_=cmd('mount -o ro /dev/vda1 /mnt');assert rc==0,'test folder mount failed'
            rc,output=cmd('sh /mnt/'+script.name,820)
            print(output[-10000:],flush=True)
            complete_log=log.read_text(encoding='utf-8',errors='replace');mount_ok=all(re.search(r'(?m)^WINMONY_MOUNT_OK='+re.escape(x['name'])+r'\s*$',complete_log) for x in images)
            if not mount_ok or rc!=0:raise RuntimeError('Fast service probe failed')
            init_probe_ok=True
            workflow.event('rootfs','complete','PC verified read-only images mounted; previously verified native ARM64 toybox')
            workflow.event('services','in_progress','原版鸿蒙启动已提交；持续采集实时服务和桌面状态，无需反复重启。')
            try:
                if cli.storage_only:raise RuntimeError('Storage-only run: no graphics capture')
                capture_qmp_screenshot(qmp_port,workflow.STATE/'pc-live-droidmony-receipt-diagnostic.ppm')
                print('PC_DISPLAY_DIAGNOSTIC_SCREENSHOT_SAVED',flush=True)
            except Exception as e:print('DISPLAY_CAPTURE_FAILED',str(e),flush=True)
            # Only scoped guest actions from this local test request file are allowed.
            root=workflow.STATE
            request_file=root/'live-guest-request.json'
            receipt_file=root/'live-guest-receipt.json'
            available={
                'status':'ps | grep -Ei "foundation|render_service|launcher|sceneboard|appspawn|samgr|hdf" ; cat /tmp/actual-display-bridge.log | tail -n 12',
                'render_logs':'timeout 10 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -x 2>&1 | grep -i "render_service/" | tail -n 80 | cut -c1-400',
                'foundation_logs':'timeout 10 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -x 2>&1 | grep -iE "foundation/|BundleMgr|launcher|sceneboard|WindowManager|AbilityManager" | tail -n 80 | cut -c1-400',
                'bundles':'timeout 10 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/bm bm dump -a 2>&1 | grep -iE "launcher|scene|failed|error|bundle" | tail -n 80 | cut -c1-400',
                'abilities':'timeout 10 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/aa aa dump -a 2>&1 | tail -n 80 | cut -c1-400',
                'launcher_files':'find /tmp/hmroot/system /tmp/hmroot/sys_prod /tmp/hmroot/chip_prod -maxdepth 6 -iname "*launcher*" 2>/dev/null | head -n 80',
                'sceneboard_manifest':'unzip -l /tmp/hmroot/system/app/SceneBoard/SceneBoard.hap | grep -E "module.json|pack.info|config.json" ; unzip -p /tmp/hmroot/system/app/SceneBoard/SceneBoard.hap module.json | head -c 18000',
                'base_services':'ps | grep -Ei "foundation|bundle|ability|samgr|appspawn|sceneboard|render" ; timeout 10 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hidumper hidumper -ls 2>&1 | head -n 80',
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
                'disk_fscrypt_feature':f'test "$(awk \'$2 == "/tmp/hmroot/data" {{ print $1 }}\' /proc/mounts)" = {data_dev} && echo WINMONY_VIRTUAL_FS_FEATURE_INCOMPAT_HEX && od -An -tx4 -j1120 -N4 {data_dev} && echo WINMONY_VIRTUAL_FS_FEATURE_RO_COMPAT_HEX && od -An -tx4 -j1124 -N4 {data_dev}',
                'huks_logs_exact':'(t=$(mktemp /tmp/winmony-hilog.XXXXXX) || exit 1; timeout 30 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -z 80 -e "HUKS|Hks|huks_service" > "$t" 2>&1; rc=$?; tail -n 80 "$t" | cut -c1-320; rm -f "$t"; exit "$rc")',
                'account_logs_exact':'(t=$(mktemp /tmp/winmony-hilog.XXXXXX) || exit 1; timeout 30 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -z 100 -e "AccountMgr|accountmgr|OsAccount|LocalAccount|StorageManager|StorageDaemon|fscrypt" > "$t" 2>&1; rc=$?; tail -n 100 "$t" | cut -c1-320; rm -f "$t"; exit "$rc")',
                'useriam_logs_exact':'(t=$(mktemp /tmp/winmony-hilog.XXXXXX) || exit 1; timeout 30 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -z 100 -e "UserAuth|UserIdm|PinAuth|useriam|PIN_AUTH|USER_AUTH" > "$t" 2>&1; rc=$?; tail -n 100 "$t" | cut -c1-320; rm -f "$t"; exit "$rc")',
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
            available.update({k:v for k,v in READ_ONLY_ACTIONS.items() if cli.trace_bms or k in ('service_policy','foundation_exit')})
            available["init_errors"] = r"""echo WINMONY_INIT_STDERR; tail -n 100 /tmp/init.log | cut -c1-300; echo WINMONY_INIT_EARLY_ERRORS; tr '<' '\n' < /tmp/run/kmsg | grep -iE 'init.*(fail|error|warning|exit|timeout)' | tail -n 140 | cut -c1-300"""
            if cli.storage_trace:
                available["storage_trace"] = """echo WINMONY_STORAGE_METADATA_ONLY; grep -E '^WMSTORAGE |^WMFSCRYPT ' /tmp/run/rt.log | tail -n 180"""
                available["storage_trace_failures"] = """echo WINMONY_STORAGE_METADATA_FAILURES; grep -E '^WMSTORAGE |^WMFSCRYPT ' /tmp/run/rt.log | grep -E 'rc=-[0-9]+$' | tail -n 130"""
            available["auth_hosts"] = r"""ps | grep -Ei 'hdf_devhost|pin_auth_host|user_auth_host|useriam'; tr '<' '\n' </tmp/run/kmsg | grep -iE 'pin_auth_host|user_auth_host|hdf_devhost|useriam' | tail -n 90 | cut -c1-300"""
            available["boot_milestones"] = r"""tr '<' '\n' </tmp/run/kmsg | grep -E 'SA:(401|550|200|5003)( |$)|bootevent\.(bms|account|launcher|wms|renderservice|boot\.completed)' | tail -n 70 | cut -c1-250"""
            available["account_boot_errors"] = r"""timeout 45 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -x 2>&1 | grep -iE 'accountmgr/' | grep -iE 'tee|GetOsAccountType|Init.*Account|Activate|Create|Storage|4194355|4194349|fail|error' | tail -n 140 | cut -c1-320"""
            available["storage_boot_errors"] = r"""timeout 45 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -x 2>&1 | grep -iE 'storage_daemon/|storage_manager/' | grep -iE 'fscrypt|key|user|crypt|prepare|activate|fail|error' | tail -n 140 | cut -c1-320"""
            available["huks_default_errors"] = r"""timeout 45 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -x 2>&1 | grep -iE 'huks_service/' | grep -iE 'invalid|file|storage|12000004|error|fail' | tail -n 100 | cut -c1-280"""
            available["original_fscrypt_policy"] = """echo WINMONY_ORIGINAL_FSCRYPT_PARAM; timeout 10 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/param param get fscrypt.policy.config; echo WINMONY_REAL_DATA_MOUNT; grep ' /tmp/hmroot/data ' /proc/mounts; echo WINMONY_STORAGE_TRACE_FSCRYPT; grep '^WMFSCRYPT ' /tmp/run/rt.log | tail -n 70; true"""
            available["original_fscrypt_directory_policies"] = "test -x /mnt/guest-fscrypt-policy-report && /mnt/guest-fscrypt-policy-report"
            available["sceneboard_bundle"] = "timeout 45 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/bm bm dump -n com.ohos.sceneboard"
            available["render_fault"] = "test -r /tmp/original-render-fault.log && tail -n 100 /tmp/original-render-fault.log"
            available["native_display_events"] = "echo WINMONY_ACTUAL_DISPLAY_EVENTS; tail -n 70 /tmp/actual-display-bridge.log; echo WINMONY_ACTUAL_RENDER_STATE; ps | grep -Ei 'foundation|render_service|sceneboard'; true"
            available["virtual_userdata_metadata"] = """echo WINMONY_DATA_DEVICE_METADATA; awk '$2=="/tmp/hmroot/data" {print $1,$2,$3,$4}' /proc/mounts; ls -ldn /tmp/hmroot/dev/block /tmp/hmroot/dev/block/by-name /tmp/hmroot/dev/block/by-name/userdata 2>&1; echo WINMONY_ORIGINAL_USERDATA_LOOKUP; timeout 15 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/toybox toybox readlink -f /dev/block/by-name/userdata 2>&1; true"""
            available["account_owner_view"] = """echo WINMONY_PHYSICAL_ACCOUNT_DIRS; ls -ldn /tmp/hmroot/data/service/el1/public/account /tmp/hmroot/data/service/el1/public/database/os_account_mgr_service /tmp/hmroot/data/service/el1/public/huks_service /tmp/hmroot/data/service/el1/public/storage_daemon 2>&1; echo WINMONY_ORIGINAL_ACCOUNT_DIRS; timeout 20 /mnt/msh-storage-trace /tmp/hmroot /system/bin/toybox toybox ls -ldn /data/service/el1/public/account /data/service/el1/public/database/os_account_mgr_service /data/service/el1/public/huks_service /data/service/el1/public/storage_daemon 2>&1; true"""
            if cli.account_owner_trace:
                available["account_owner_view"]=available["account_owner_view"].replace("/mnt/msh-storage-trace","/mnt/msh-account-owner")
                available["owner_trace"] = """echo WINMONY_OWNER_REAL_METADATA; grep '^WMOWNER ' /tmp/run/rt.log | tail -n 120"""
            available["account_paths"] = """for d in /tmp/hmroot/data/service/el1/public/account /tmp/hmroot/data/service/el1/public/account/osAccount /tmp/hmroot/data/service/el1/public/database/os_account_mgr_service /tmp/hmroot/data/service/el1/public/for-all-app/account /tmp/hmroot/data/service/el2/100 /tmp/hmroot/data/app/el1/100 /tmp/hmroot/data/app/el2/100; do ls -ldn "$d"; done"""
            available["service_processes"] = """ps | grep -Ei 'init|foundation|storage|huks|accountmgr|useriam|appspawn|samgr|render_service'; free -m; cat /proc/swaps; echo WINMONY_EXACT_RUNTIME_LOG; ls -l /tmp/init.log /tmp/run/rt.log /tmp/run/kmsg"""
            available["account_dump"] = r"""(t=$(mktemp /tmp/winmony-account.XXXXXX) || exit 1; timeout 30 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/acm acm dump -a > "$t" 2>&1; rc=$?; head -n 90 "$t"; rm -f "$t"; exit "$rc")"""

            if cli.storage_only:
                available['status']='ps | grep -Ei "foundation|storage|huks|accountmgr|useriam|appspawn|samgr"'
            tag=str(time.time_ns())
            (root/'live-guest-session.json').write_text(json.dumps({'run':tag,'qmp_port':qmp_port,'qemu_pid':proc.pid,'active':True,'trace_bms':cli.trace_bms}),encoding='utf-8')
            last_id=None;until=time.monotonic()+cli.minutes*60;next_sample=0
            try:
                while proc.poll() is None and time.monotonic()<until and not serial_broken:
                    if request_file.exists():
                        try:
                            req=json.loads(request_file.read_text(encoding='utf-8'))
                            if req.get('run')==tag and req.get('id')!=last_id:
                                last_id=req['id']; action=req.get('action')
                                if action=='stop':break
                                command=available.get(action)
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
            if not serial_broken: send('poweroff')
            try:proc.wait(timeout=45)
            except subprocess.TimeoutExpired:print('ISOLATED_GUEST_SHUTDOWN_TIMEOUT',flush=True)
        except Exception as e:
            print('PC_FILESYSTEM_PROBE_BLOCKED',str(e),flush=True);workflow.event('graphics','in_progress',f'系统服务探测：{str(e)[:250]}')
        finally:
            if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
    if cli.restore_checkpoint_sha256:
        if sha256_file(data_disk)!=cli.restore_checkpoint_sha256:raise RuntimeError('Private checkpoint changed; stop for diagnosis')
        print('WINMONY_PRIVATE_CHECKPOINT_UNCHANGED',flush=True)
    print('PC_READONLY_MOUNTS',mount_ok,'ORIGINAL_INIT_PROBE_COMPLETED',init_probe_ok,'SERIAL_SYNCHRONIZED',not serial_broken,'SERVICES_FULLY_VERIFIED',services_ok,flush=True)
    return 0 if mount_ok and init_probe_ok and not serial_broken else 2
if __name__=='__main__':raise SystemExit(main())
