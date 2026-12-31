"""Local firmware import and engineering progress journal. No firmware is bundled."""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, os, pathlib, re, struct, zipfile
BASE=pathlib.Path(__file__).resolve().parent
STATE=BASE/'.local-state'
LOG=STATE/'workflow.jsonl'
DESKTOP_URL='https://update.dbankcdn.com/download/data/pub_13/HWHOTA_hota_900_9/b3/v3/1T3Rl5lJSrmu4ysms3HOZw/full/update_full_base.zip'
PC_MODEL='HAD-W24'
KNOWN_SHA='e8f1756c61534db153b88d0c6a981abdd66e65e327f38705def04d2e92489209'
STAGES=[('arm64','ARM64 指令转译'),('guest','完整 ARM64 Linux 客体'),('runtime','Droidmony 运行时入口'),('loader','运行时加载独立程序'),('rootfs','鸿蒙用户态程序与根文件系统'),('services','鸿蒙系统服务启动'),('display_bridge','虚拟显卡实际像素输出'),('graphics','图形、音频与输入桥接'),('desktop','真实鸿蒙桌面启动'),('sharing','文件双向互通')]
def event(stage,status,message,done=None,total=None):
    STATE.mkdir(exist_ok=True)
    d={'time':dt.datetime.now().isoformat(timespec='seconds'),'stage':stage,'status':status,'message':message}
    if done is not None:d['done']=int(done)
    if total is not None:d['total']=int(total)
    with LOG.open('a',encoding='utf-8') as f:f.write(json.dumps(d,ensure_ascii=False)+'\n')
def events():
    if not LOG.exists():return []
    out=[]
    for line in LOG.read_text(encoding='utf-8',errors='replace').splitlines():
        try:out.append(json.loads(line))
        except ValueError:continue
    return out
def stage_snapshot():
    current={}
    for e in events(): current[e['stage']]=e
    return current
def init_verified():
    if LOG.exists():return
    event('arm64','complete','QEMU TCG ARM64 ELF 实测执行，退出码 0')
    event('guest','complete','Alpine Linux 7.3.9 ARM64 完整启动，uname -m=aarch64')
    event('runtime','complete','公开 Droidmony msh 编译，实际客体执行显示用法；只读测试目录映射成功')
    event('loader','pending','下一步：运行时加载独立静态 ARM64 程序验证')
    event('rootfs','pending','待构建合法导入的鸿蒙运行环境；固件不内置')
    event('graphics','pending','待完成 Intel/虚拟图形、输入及音频桥接')
    event('desktop','pending','未通过实际鸿蒙桌面启动')
    event('sharing','pending','仅验证过测试客体只读映射；双向互通待验证')

def read_exact(f,n):
    b=f.read(n)
    if len(b)!=n:raise ValueError('固件头截断')
    return b
def table(f,total):
    h=read_exact(f,180);size=struct.unpack_from('<H',h,178)[0]
    if not size or size%87 or size>30000:raise ValueError('无法识别 L2 分区表')
    p=read_exact(f,size)
    if read_exact(f,16).rstrip(b'\x00 ')!=b'update/info.bin':raise ValueError('不支持的固件结构')
    typ=struct.unpack('<H',read_exact(f,2))[0]
    if typ==6:read_exact(f,16)
    elif typ!=8:raise ValueError('不支持的固件元数据类型')
    sig=struct.unpack('<I',read_exact(f,4))[0]
    if sig>32<<20:raise ValueError('元数据长度异常')
    read_exact(f,sig)
    out=[]
    for i in range(0,size,87):
        q=p[i:i+87];name=q[:47].split(b'\x00',1)[0].decode('ascii').lstrip('/');n=struct.unpack_from('<Q',q,47)[0]
        if not re.fullmatch(r'[A-Za-z0-9_.-]+',name) or name in ('.','..') or n>total:raise ValueError('分区字段异常')
        out.append({'name':name,'bytes':n})
    if len({r['name'] for r in out})!=len(out) or f.tell()+sum(r['bytes'] for r in out)!=total:raise ValueError('分区表与 update.bin 长度不符')
    return out
def small(z,name):
    info=z.getinfo(name)
    if info.file_size>65536:raise ValueError('元数据过大')
    return z.read(name).decode('utf-8','replace').strip('\x00\r\n')
def inspect(path,profile='pc',progress=lambda done,total:None,cancel=lambda:False):
    if profile not in ('pc','mobile'):raise ValueError('无效设备配置')
    p=pathlib.Path(path).resolve(strict=True)
    if not p.is_file() or p.suffix.lower()!='.zip':raise ValueError('请选择合法取得的华为固件 ZIP')
    before=p.stat()
    with zipfile.ZipFile(p) as z:
        names=z.namelist()
        if len(names)!=len(set(names)) or not {'update.bin','package_info','VERSION.mbn'}.issubset(names):raise ValueError('不是支持的华为 OTA 完整基础包')
        package=dict(line.split('=',1) for line in small(z,'package_info').splitlines() if '=' in line)
        version=small(z,'VERSION.mbn');model=package.get('deviceModel','未知')
        if package.get('packageType')!='BASE':raise ValueError('请导入 BASE 完整固件，不是增量/CUST/预装包')
        if profile=='pc' and model!=PC_MODEL:raise ValueError(f'当前 PC 导入仅接受已知机型 {PC_MODEL}；识别到 {model}')
        if profile=='mobile' and model==PC_MODEL:raise ValueError('此文件是 MateBook PC 固件，请选择 PC 配置')
        info=z.getinfo('update.bin')
        with z.open(info) as f:partitions=table(f,info.file_size)
    event('import-'+profile,'in_progress',f'已识别 {model} · {version}，开始计算本地 SHA256',0,before.st_size)
    h=hashlib.sha256();done=0;last=-1
    with p.open('rb') as f:
        while True:
            if cancel():raise InterruptedError('用户取消导入校验')
            block=f.read(4<<20)
            if not block:break
            h.update(block);done+=len(block);pct=done*100//max(1,before.st_size)
            if pct!=last:progress(done,before.st_size);last=pct
    after=p.stat()
    if before.st_size!=after.st_size or before.st_mtime_ns!=after.st_mtime_ns or done!=before.st_size:raise ValueError('文件在校验期间发生变化')
    digest=h.hexdigest()
    result={'profile':profile,'path':str(p),'bytes':done,'model':model,'version':version,'versionCode':package.get('versionCode'),'sha256':digest,'known_sample':profile=='pc' and digest==KNOWN_SHA,'partitions':partitions,'signature_verified':False,'ready_to_boot':False}
    STATE.mkdir(exist_ok=True);record=STATE/('firmware-'+profile+'.json');tmp=record.with_suffix('.tmp');tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,record)
    event('import-'+profile,'complete',f'{model} 固件结构与本地 SHA256 校验完成；尚未验证官方签名或可启动性',done,done);return result
def record(profile):
    p=STATE/('firmware-'+profile+'.json')
    try:return json.loads(p.read_text(encoding='utf-8'))
    except (OSError,ValueError):return None
def main():
    ap=argparse.ArgumentParser();sub=ap.add_subparsers(dest='cmd',required=True)
    i=sub.add_parser('inspect');i.add_argument('path');i.add_argument('--profile',choices=['pc','mobile'],default='pc')
    e=sub.add_parser('event');e.add_argument('stage');e.add_argument('status');e.add_argument('message')
    s=ap.parse_args();init_verified()
    if s.cmd=='event':event(s.stage,s.status,s.message);return
    print(json.dumps(inspect(s.path,s.profile,lambda d,t:print(f'IMPORT {d}/{t}',flush=True)),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
