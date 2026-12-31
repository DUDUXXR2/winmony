"""Guarded, real Mesa CPU backend integration for the original native display snapshot."""
from pathlib import Path
import hashlib,json,re
ARTIFACTS=("guest-mesa-needed-rewrite","libwmguard.so","libwinmony_mesa_vulkan.so")
LIBRARIES=("libLLVM.so.23.1","libSPIRV-Tools.so","libX11-xcb.so.1","libXau.so.6","libXdmcp.so.6","libbsd.so.0","libdisplay-info.so.3","libdrm.so.2","libexpat.so.1","libffi.so.8","libgcc_s.so.1","liblzma.so.5","libmd.so.0","libstdc++.so.6","libudev.so.1","libvulkan_lvp.so","libwayland-client.so.0","libxcb-dri3.so.0","libxcb-present.so.0","libxcb-randr.so.0","libxcb-shm.so.0","libxcb-sync.so.1","libxcb-xfixes.so.0","libxcb.so.1","libxml2.so.2","libxshmfence.so.1","libz.so.1","libzstd.so.1")
DRIVER_SHA="8c189c92db0e69a6b823f797f6d76b2863a7cd917e5c9258b5a0b6c489542fcf"
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def prepare_mesa_software(lab,receipt):
    lab=Path(lab).resolve(strict=True);receipt=Path(receipt).resolve(strict=True)
    if not receipt.is_relative_to(lab):raise RuntimeError("Mesa receipt must be local lab file")
    proof=json.loads(receipt.read_text(encoding="utf-8"));serial=(lab/proof["serial_log"]).resolve(strict=True)
    if not serial.is_relative_to(lab) or digest(serial)!=proof["serial_sha256"]:raise RuntimeError("Mesa native buffer receipt changed")
    text=serial.read_text(encoding="utf-8",errors="replace")
    for marker in ("WINMONY_MESA_NORMAL_CANCEL_GUARD_DEPENDENCY","WINMONY_NATIVE_EXTERNAL_IMAGE_QUERY_VERIFIED","WINMONY_NATIVE_API_UPLOAD_RELEASE_VERIFIED pixels=1024000","WINMONY_NATIVE_API_RENDER_RELEASE_VERIFIED pixels=1024000","WINMONY_MESA_NATIVE_BUFFER_DIAGNOSTIC_END"):
        if not re.search(r"(?m)^"+re.escape(marker)+r"\s*$",text):raise RuntimeError("Missing actual native-buffer evidence "+marker)
    if not re.search(r"(?m)^WINMONY_DONE_"+re.escape(proof["successful_receipt"])+r"=0\s*$",text):raise RuntimeError("Missing exact successful guest receipt")
    pkg=(lab/"fscrypt-probe/offline").resolve(strict=True)
    if not proof.get("guest_apk_verify") or len(proof["packages"])!=27 or set(proof["artifacts"])!=set(ARTIFACTS):raise RuntimeError("Incomplete GPU software dependency verification")
    for rel,sha in {**proof["packages"],**proof["artifacts"]}.items():
        p=(pkg/rel).resolve(strict=True)
        if not p.is_relative_to(pkg) or digest(p)!=sha:raise RuntimeError("Mesa verified input changed "+rel)
    return pkg
def mesa_stage_plan(lines,device):
    if not re.fullmatch(r"/dev/vd[a-z]",device):raise RuntimeError("Unexpected Mesa package device")
    marker="echo WINMONY_ORIGINAL_VULKAN_RETAINED_NO_EXTERNAL_REFERENCE"
    starts=[i for i,l in enumerate(lines) if l==marker]
    init=[i for i,l in enumerate(lines) if l.startswith("env PATH=/system/bin:/bin:/sbin ") and "1/tmp/hmroot /system/bin/init" in l]
    if len(starts)!=1 or len(init)!=1 or starts[0]>=init[0]:raise RuntimeError("Expected exact BMS graphics/init boundaries")
    stage=[
      "mkdir -p /tmp/mesa-packages",
      f"test -b {device} && test \"$(cat /sys/block/{device[5:]}/serial 2>/dev/null || cat /sys/block/{device[5:]}/device/serial)\" = WMMESA",
      f"mount -o ro {device}1 /tmp/mesa-packages",
      "apk add --no-network --repositories-file /dev/null --repository /tmp/mesa-packages/main --repository /tmp/mesa-packages/community libudev-zero mesa-vulkan-swrast=26.3.2-r0",
      "test ! -e system/lib64/winmony-mesa; mkdir system/lib64/winmony-mesa",
      "cp /tmp/mesa-packages/guest-mesa-needed-rewrite /tmp/mesa-needed-rewrite; chmod 0755 /tmp/mesa-needed-rewrite",
      'for name in '+" ".join(LIBRARIES)+'''; do
    for path in system/lib64 vendor/lib64 system/lib64/platformsdk vendor/lib64/passthrough; do
        if [ -e "$path/$name" ]; then echo WINMONY_MESA_LIBRARY_COLLISION="$path/$name"; exit 26; fi
    done
    src=/usr/lib/$name; test -f "$src" || src=/lib/$name; test -f "$src"
    dest=/tmp/hmroot/system/lib64/winmony-mesa/$name; cp -L "$src" "$dest"
    if [ "$name" = libvulkan_lvp.so ]; then echo "'''+DRIVER_SHA+'''  $dest" | sha256sum -c -; fi
    /tmp/mesa-needed-rewrite "$dest"
done''',
      "test ! -e system/lib64/winmony-mesa/libc.musl-aarch64.so.1",
      "cp /tmp/mesa-packages/libwmguard.so system/lib64/winmony-mesa/",
      "test -f system/lib64/libvulkan.so; if [ -L system/lib64/libvulkan.so ]; then rm system/lib64/libvulkan.so; fi; cp /tmp/mesa-packages/libwinmony_mesa_vulkan.so system/lib64/libvulkan.so",
      "if [ -d system/lib64/platformsdk ] && [ -f system/lib64/platformsdk/libvulkan.so ]; then if [ -L system/lib64/platformsdk/libvulkan.so ]; then rm system/lib64/platformsdk/libvulkan.so; fi; cp /tmp/mesa-packages/libwinmony_mesa_vulkan.so system/lib64/platformsdk/libvulkan.so; fi",
      "echo WINMONY_MESA_NATIVE_BUFFER_SOFTWARE_BACKEND_STAGED_NOT_DESKTOP"]
    out=list(lines);out[init[0]]=out[init[0]].replace("env PATH=","env LP_NUM_THREADS=4 LD_LIBRARY_PATH=/system/lib64/winmony-mesa PATH=",1)
    out[starts[0]:starts[0]+1]=stage;return out
