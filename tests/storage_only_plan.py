"""Storage-only plan: omit display/Vulkan overlays, leave original init and storage intact.

No fake service readiness, substituted default key level, or bypassed permissions.
The original guest may fail to bring up graphics; that is explicitly not tested.
"""

def storage_only_plan(lines):
    result=[]; skipped=None; completed=set()
    for line in lines:
        if line=="modprobe virtio_gpu || true":
            if skipped:raise RuntimeError("Unexpected nested graphics block")
            skipped="vdi"
        elif line.startswith("/mnt/guest-display-bridge /tmp/run/arena "):
            if skipped:raise RuntimeError("Unexpected nested graphics block")
            skipped="vulkan"
        if skipped:
            end={"vdi":"echo WINMONY_ACTUAL_VDI_OVERLAY_READY","vulkan":"echo WINMONY_GRAPHICS_SETUP_REUSED_NOT_REVALIDATED"}[skipped]
            if line==end:
                completed.add(skipped);skipped=None
            continue
        if line.startswith("if [ ! -e system/bin/hks_compatibility_bin ];"):
            line='if [ ! -e system/bin/hks_compatibility_bin ]; then if [ -f /mnt/public-ohos-hks_compatibility_bin ]; then cp /mnt/public-ohos-hks_compatibility_bin system/bin/hks_compatibility_bin; chmod 0755 system/bin/hks_compatibility_bin; else echo WINMONY_ORIGINAL_HKS_COMPATIBILITY_BIN_MISSING; fi; fi'
        elif line.startswith("cp /mnt/guest-huks-ndk-probe-v2 "):
            line='if [ -f /mnt/guest-huks-ndk-probe-v2 ]; then cp /mnt/guest-huks-ndk-probe-v2 system/bin/winmony-huks-probe; chmod 0755 system/bin/winmony-huks-probe; else echo WINMONY_NATIVE_HUKS_PROBE_NOT_BUILT; fi'
        elif line.startswith("cmp -s /mnt/guest-huks-ndk-probe-v2 "):
            line='if [ -f /mnt/guest-huks-ndk-probe-v2 ]; then cmp -s /mnt/guest-huks-ndk-probe-v2 system/bin/winmony-huks-probe; echo WINMONY_NATIVE_DIAGNOSTIC_BINARY_V2_VERIFIED; fi'
        if line.startswith("env PATH=/system/bin:/bin:/sbin /mnt/msh-spm-bootstrap 1/tmp/hmroot"):
            result.append("echo WINMONY_STORAGE_ONLY_NO_GRAPHICS_OR_DESKTOP_CLAIM")
        result.append(line)
    if skipped or completed!={"vdi","vulkan"}:raise RuntimeError("Expected known graphics blocks; review source before running")
    return result

def native_display_plan(lines):
    """Use the already validated virtual VDI/display/input integration while retaining
    the original firmware Vulkan and graphics libraries. No unavailable external
    reference library, fake frame, or changed security policy.
    """
    start=[i for i,l in enumerate(lines) if l=="mkdir -p vendor/lib64/passthrough system/bin"]
    end=[i for i,l in enumerate(lines) if l=="echo WINMONY_GRAPHICS_SETUP_REUSED_NOT_REVALIDATED"]
    if len(start)!=1 or len(end)!=1 or start[0]>=end[0]:raise RuntimeError("Expected exact external Vulkan replacement boundaries")
    if sum(l=="echo WINMONY_ACTUAL_VDI_OVERLAY_READY" for l in lines)!=1 or sum(l.startswith("/mnt/guest-display-bridge /tmp/run/arena ") for l in lines)!=1:raise RuntimeError("Expected actual VDI/bridge startup")
    if not any("cp /mnt/libvk_swiftshader.so " in l for l in lines[start[0]:end[0]]):raise RuntimeError("Expected known reference Vulkan replacement")
    result=list(lines[:start[0]])+["echo WINMONY_ORIGINAL_VULKAN_RETAINED_NO_EXTERNAL_REFERENCE"]+list(lines[end[0]+1:])
    for i,l in enumerate(result):
        if l.startswith("if [ ! -e system/bin/hks_compatibility_bin ];"):
            result[i]='if [ ! -e system/bin/hks_compatibility_bin ]; then if [ -f /mnt/public-ohos-hks_compatibility_bin ]; then cp /mnt/public-ohos-hks_compatibility_bin system/bin/hks_compatibility_bin; chmod 0755 system/bin/hks_compatibility_bin; else echo WINMONY_ORIGINAL_HKS_COMPATIBILITY_BIN_MISSING; fi; fi'
    return result
