"""Narrow upstream PIN-host duplicate correction, only for a verified temporary overlay."""
import hashlib,json,re
from pathlib import Path

SYSTEM="system/system/etc/init/resource_schedule_service.cfg"
CHIP="chip_prod/etc/init/hdf_devhost.cfg"

def remove_confirmed_bare_pin(schedule,firmware_hosts):
    original=json.loads(schedule)
    hosts=json.loads(firmware_hosts)
    services=original.get("services",[])
    full=[v for v in hosts.get("services",[]) if v.get("name")=="pin_auth_host"]
    users=[v for v in hosts.get("services",[]) if v.get("name")=="user_auth_host"]
    def valid(entries,name):
        if len(entries)!=1:return False
        s=entries[0];p=s.get("path",[])
        return (len(p)>=5 and p[0]=="/vendor/bin/hdf_devhost" and p[1]=="-i" and isinstance(p[2],str)
                and p[2].isdigit() and p[3:5]==["-n",name] and s.get("uid")==name)
    if not valid(full,"pin_auth_host") or not valid(users,"user_auth_host"):raise ValueError("No unique original full authentication hosts")
    bare=[v for v in services if v.get("name")=="pin_auth_host"]
    if len(bare)!=1 or bare[0].get("path")!=["/vendor/bin/hdf_devhost"] or set(bare[0])-{"name","path","writepid"}:
        raise ValueError("No unique confirmed bare duplicate")
    # Retain every other original job, declaration, permission and complete host unchanged.
    original["services"]=[v for v in services if v is not bare[0]]
    return (json.dumps(original,ensure_ascii=False,indent=2)+"\n").encode("utf-8")

def prepare_verified_pin_overlay(lab,receipt,source_sha,output_dir):
    receipt=Path(receipt).resolve(strict=True); lab=Path(lab).resolve()
    if receipt.name!="receipt.json" or receipt.parent.parent!=lab/"auth-host-config" or not re.fullmatch(r"[0-9a-f]{12}",receipt.parent.name):
        raise ValueError("Expected local read-only auth host configuration receipt")
    r=json.loads(receipt.read_text(encoding="utf-8"))
    if r.get("source_sha256")!=source_sha:raise ValueError("Configuration source firmware mismatch")
    def load(rel):
        f=(receipt.parent/"configs"/rel).resolve(strict=True)
        if not f.is_relative_to((receipt.parent/"configs").resolve()):raise ValueError("Invalid config path")
        data=f.read_bytes();sha=hashlib.sha256(data).hexdigest()
        if sha!=r["files"].get(rel):raise ValueError("Original config SHA mismatch")
        return data,sha
    schedule,sys_sha=load(SYSTEM);hosts,chip_sha=load(CHIP)
    result=remove_confirmed_bare_pin(schedule,hosts)
    dest=Path(output_dir)/("pin-host-schedule-"+receipt.parent.name+".cfg")
    if dest.exists() and dest.read_bytes()!=result:raise RuntimeError("Existing candidate overlay changed")
    if not dest.exists():dest.write_bytes(result)
    return dest.name,sys_sha,chip_sha

def pin_host_plan(lines,prepared):
    name,sys_sha,chip_sha=prepared
    result=list(lines)
    anchor="echo WINMONY_ROOT_READY"
    if result.count(anchor)!=1:raise RuntimeError("Unknown root setup sequence")
    i=result.index(anchor)
    result[i:i]=[
        f'test "$(sha256sum system/etc/init/resource_schedule_service.cfg | cut -d" " -f1)" = {sys_sha}',
        f'test "$(sha256sum chip_prod/etc/init/hdf_devhost.cfg | cut -d" " -f1)" = {chip_sha}',
        f'cp /mnt/{name} system/etc/init/resource_schedule_service.cfg',
        f'cmp -s /mnt/{name} system/etc/init/resource_schedule_service.cfg',
        "echo WINMONY_UPSTREAM_PIN_HOST_DUPLICATE_REMOVED",
    ]
    return result
