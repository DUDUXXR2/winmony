"""Host CPU/memory discovery and architecture-neutral QEMU TCG sizing."""
from __future__ import annotations
import ctypes as c,json,os,platform,struct
from dataclasses import dataclass,asdict
@dataclass(frozen=True)
class HostResources:
    cpu_name:str
    vendor:str
    architecture:str
    physical_cores:int
    logical_cpus:int
    memory_mib:int
    available_mib:int

def discover():
    logical=max(1,os.cpu_count() or 1);cores=max(1,logical//2);vendor='unknown';name=platform.processor() or platform.machine();total=8192;avail=4096
    if platform.system()=='Windows':
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
                name=winreg.QueryValueEx(key,'ProcessorNameString')[0].strip();v=winreg.QueryValueEx(key,'VendorIdentifier')[0];vendor={'GenuineIntel':'intel','AuthenticAMD':'amd'}.get(v,v)
        except OSError:pass
        k=c.WinDLL('kernel32',use_last_error=True);n=c.c_ulong(0);fn=k.GetLogicalProcessorInformationEx;fn.argtypes=[c.c_int,c.c_void_p,c.POINTER(c.c_ulong)];fn.restype=c.c_int
        fn(0,None,c.byref(n))
        if 0<n.value<2**20:
            buf=c.create_string_buffer(n.value)
            if fn(0,buf,c.byref(n)):
                pos=0;count=0
                while pos+8<=n.value:
                    rel,size=struct.unpack_from('<II',buf.raw,pos)
                    if size<8 or pos+size>n.value:break
                    if rel==0:count+=1
                    pos+=size
                if pos==n.value and count:cores=min(count,logical)
        class Memory(c.Structure):
            _fields_=[('dwLength',c.c_ulong),('dwMemoryLoad',c.c_ulong),('ullTotalPhys',c.c_ulonglong),('ullAvailPhys',c.c_ulonglong),('ullTotalPageFile',c.c_ulonglong),('ullAvailPageFile',c.c_ulonglong),('ullTotalVirtual',c.c_ulonglong),('ullAvailVirtual',c.c_ulonglong),('ullAvailExtendedVirtual',c.c_ulonglong)]
        m=Memory();m.dwLength=c.sizeof(m)
        if k.GlobalMemoryStatusEx(c.byref(m)):total=m.ullTotalPhys//2**20;avail=m.ullAvailPhys//2**20
    return HostResources(name,vendor,platform.machine().lower(),cores,logical,total,avail)

def sizing(h):
    # Preserve at least two logical CPUs where possible and half of installed RAM.
    max_cpu=max(1,min(16,h.logical_cpus-max(1,min(2,h.logical_cpus//2))))
    recommended_cpu=max(1,min(max_cpu,h.physical_cores,8))
    mem_limit=max(1024,min(16384,(h.memory_mib//2//1024)*1024))
    # Keep at least 2 GiB from currently available RAM for interactive host tasks.
    usable=max(1024,min(mem_limit,((h.available_mib-2048)//1024)*1024))
    recommended_mem=min(4096,usable) if h.memory_mib>=15000 else min(2048,usable)
    return {'max_vcpus':max_cpu,'recommended_vcpus':recommended_cpu,'max_memory_mib':mem_limit,'recommended_memory_mib':recommended_mem,'memory_options':list(range(1024,mem_limit+1,1024)),'translation':'tcg,thread=multi,tb-size=256','guest_cpu':'cortex-a57','same_isa_virtualization':h.architecture in ('arm64','aarch64')}
def resource_plan():return sizing(discover())
if __name__=='__main__':
    h=discover(); print(json.dumps({'host':asdict(h),'plan':sizing(h)},indent=2))
