"""Winmony guest settings. Host-specific diagnostics are never put in source control."""
from __future__ import annotations
from dataclasses import dataclass,asdict,field
from pathlib import Path
import json,os,subprocess,re,shutil
import workflow
from host_resources import resource_plan,discover
@dataclass(frozen=True)
class VMSettings:
    cpus:int=field(default_factory=lambda:resource_plan()['recommended_vcpus'])
    memory_mib:int=field(default_factory=lambda:resource_plan()['recommended_memory_mib'])
    network:str='offline'
    display:str='serial'
    full_screen:bool=False
    test_disk:bool=False
    shared_probe:bool=False
    usb_input:bool=True
    def checked(self):
        limits=resource_plan()
        if type(self.cpus) is not int or not 1<=self.cpus<=limits['max_vcpus']:raise ValueError('vCPU exceeds host resource limit')
        if type(self.memory_mib) is not int or self.memory_mib not in limits['memory_options']:raise ValueError('Guest RAM exceeds host resource limit')
        if self.network not in ('offline','nat'):raise ValueError('仅支持离线或用户主动选择 NAT')
        if self.display not in ('serial','window'):raise ValueError('无效显示方式')
        return self
    @classmethod
    def load(cls):
        p=workflow.STATE/'vm-settings.json'
        try:return cls(**json.loads(p.read_text(encoding='utf-8'))).checked()
        except (OSError,TypeError,ValueError):return cls()
    def save(self):
        self.checked();workflow.STATE.mkdir(exist_ok=True);dest=workflow.STATE/'vm-settings.json';tmp=dest.with_suffix('.tmp');tmp.write_text(json.dumps(asdict(self),indent=2),encoding='utf-8');os.replace(tmp,dest)
    def apply(self,args:list[str],cfg):
        self.checked();h=discover();
        if h.available_mib<self.memory_mib+1024:raise RuntimeError('Insufficient available host RAM; choose a smaller guest memory')
        a=args.copy();a[a.index('-smp')+1]=str(self.cpus);a[a.index('-m')+1]=str(self.memory_mib)
        if self.network=='nat':a[a.index('-nic')+1]='user,model=virtio-net-pci'
        if self.display=='window':
            a[a.index('-display')+1]='gtk';a+=['-device','virtio-gpu-pci']
            if self.usb_input:a+=['-device','qemu-xhci','-device','usb-kbd','-device','usb-tablet']
            if self.full_screen:a+=['-full-screen']
        if self.test_disk:
            disk=(cfg.lab/'winmony-data'/'linux-test'/'test-data.qcow2').resolve()
            if not disk.is_relative_to(cfg.lab) or not disk.is_file():raise RuntimeError('请先创建专用测试虚拟磁盘')
            a+=['-drive',f'if=none,id=datadisk,format=qcow2,file={disk},snapshot=on','-device','virtio-blk-pci,drive=datadisk']
        return a

def create_test_disk(cfg):
    disk=(cfg.lab/'winmony-data'/'linux-test'/'test-data.qcow2').resolve()
    if not disk.is_relative_to(cfg.lab):raise RuntimeError('Invalid disk path')
    disk.parent.mkdir(parents=True,exist_ok=True)
    if disk.exists():return disk
    if shutil.disk_usage(disk.parent).free<12*1024**3:raise RuntimeError('磁盘空间不足')
    image=cfg.qemu/'bin'/'qemu-img.exe'
    env=os.environ.copy();env['PATH']=str(cfg.qemu/'bin')+os.pathsep+env.get('PATH','');env['TEMP']=str(cfg.temp);env['TMP']=str(cfg.temp)
    p=subprocess.run([str(image),'create','-f','qcow2',str(disk),'8G'],env=env,cwd=cfg.lab,capture_output=True,timeout=15,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if p.returncode!=0:raise RuntimeError('创建测试盘失败')
    info=json.loads(subprocess.check_output([str(image),'info','--output=json',str(disk)],env=env,cwd=cfg.lab,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)))
    if info['format']!='qcow2' or info['virtual-size']!=8*1024**3:raise RuntimeError('测试盘验证失败')
    workflow.event('storage','complete','已创建 8 GiB 稀疏测试 qcow2 磁盘；不连接实体盘')
    return disk
def capabilities(cfg):
    env=os.environ.copy();env['PATH']=str(cfg.qemu/'bin')+os.pathsep+env.get('PATH','');env['TEMP']=str(cfg.temp);env['TMP']=str(cfg.temp)
    out=subprocess.run([str(cfg.executable()),'-device','help'],cwd=cfg.lab,env=env,capture_output=True,timeout=20,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    names=set(re.findall(r'name "([^"]+)"',(out.stdout+out.stderr).decode('utf-8','replace')))
    want=('virtio-net-pci','virtio-gpu-pci','virtio-gpu-gl-pci','qemu-xhci','usb-kbd','usb-tablet','usb-host','virtio-sound-pci','intel-hda','hda-duplex')
    return {n:n in names for n in want}
