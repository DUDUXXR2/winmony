"""Hardware compatibility rules. Never mark a guest renderer ready from host-only tests."""
from __future__ import annotations
import json,os,platform,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def assess(devices,guest_evidence=None):
    vendors={'0x8086':'intel','0x10de':'nvidia','0x1002':'amd'}
    passed=[];seen=set()
    for d in devices:
        if not isinstance(d,dict):continue
        key=(d.get('vendor_id'),d.get('device_id'),d.get('name'))
        if key in seen:continue
        seen.add(key)
        if d.get('logical_device')=='vkCreateDevice=0' and d.get('queue_idle_result')==0 and d.get('gpu_fill_verified') is True and d.get('bytes_verified')==65536:
            passed.append({'name':d.get('name'),'vendor':vendors.get(d.get('vendor_id'),'other'),'vendor_id':d.get('vendor_id'),'device_id':d.get('device_id'),'device_type':d.get('device_type'),'vulkan_api':d.get('vulkan_api')})
    # A discrete GPU may be preferred for performance, but the API remains identical.
    passed.sort(key=lambda d:d.get('device_type')!=2)
    selected=passed[0] if passed else None
    evidence=guest_evidence or {}; guest_ready=bool(selected and evidence.get('backend')=='vulkan' and evidence.get('host_vendor_id')==selected['vendor_id'] and evidence.get('host_device_id')==selected['device_id'] and evidence.get('harmony_frame_verified') is True and evidence.get('output_pixels_verified') is True)
    return {'host_command_test_passed':bool(passed),'selected_gpu':selected,'eligible_gpus':passed,'harmony_hardware_rendering_verified':guest_ready,'recommended_display':'host-vulkan' if guest_ready else 'virtio-software','hardware_status':'verified_guest' if guest_ready else 'host_only' if passed else 'unsupported_or_not_tested'}

def scan():
    if platform.system()!='Windows':return assess([])
    env=os.environ.copy();env['PYTHONDONTWRITEBYTECODE']='1'
    p=subprocess.run([sys.executable,'-B',str(ROOT/'tests'/'probe_host_vulkan.py')],cwd=ROOT,env=env,capture_output=True,timeout=30,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try: report=json.loads(p.stdout.decode('utf-8','replace'));return assess(report.get('devices',[]))
    except (ValueError,TypeError):return assess([])

if __name__=='__main__':
    data=scan();print(json.dumps(data,indent=2));raise SystemExit(0 if data['host_command_test_passed'] else 2)
