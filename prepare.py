"""Prepare user-provided firmware filesystem images without modifying the OTA.
Only named userland filesystem partitions are copied; no bootloader, TEE or device flashing.
"""
from __future__ import annotations
import argparse, hashlib, json, os, pathlib, re, shutil, struct, time, zipfile
import workflow
from partition_paths import configured_overflow, verify_image_path
BASE=pathlib.Path(__file__).resolve().parent
SELECTED={'system','sys_prod','chip_prod','vendor','anco_hmos','cust','version','product','odm'}
BLOCK=4<<20
def read_table(f,total):
    h=workflow.read_exact(f,180);n=struct.unpack_from('<H',h,178)[0]
    if not n or n%87 or n>30000:raise ValueError('L2 table invalid')
    data=workflow.read_exact(f,n)
    if workflow.read_exact(f,16).rstrip(b'\x00 ')!=b'update/info.bin':raise ValueError('L2 metadata invalid')
    t=struct.unpack('<H',workflow.read_exact(f,2))[0]
    if t==6:workflow.read_exact(f,16)
    elif t!=8:raise ValueError('L2 type invalid')
    sn=struct.unpack('<I',workflow.read_exact(f,4))[0]
    if sn>32<<20:raise ValueError('L2 metadata too large')
    workflow.read_exact(f,sn)
    rows=[]
    for i in range(0,n,87):
        a=data[i:i+87];name=a[:47].split(b'\x00',1)[0].decode('ascii').lstrip('/');length=struct.unpack_from('<Q',a,47)[0]
        if not re.fullmatch(r'[A-Za-z0-9_.-]+',name) or name in ('.','..') or length>total:raise ValueError('Unsafe partition field')
        rows.append((name,length,a[55:87].hex()))
    if len({name for name,_,_ in rows})!=len(rows) or f.tell()+sum(n for _,n,_ in rows)!=total:raise ValueError('L2 boundaries mismatch')
    return rows
def hash_file(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(BLOCK),b''):h.update(b)
    return h.hexdigest()
def filesystem_type(path):
    with path.open('rb') as head:
        b=head.read(4096)
    if b[1024:1028]==bytes.fromhex('e2e1f5e0'):return 'erofs'
    if b[1080:1082]==bytes.fromhex('53ef'):return 'ext4'
    raise ValueError(f'Unrecognized filesystem header: {path.name}')


def consume(f,n,sink=None,digest=None,report=None):
    while n:
        x=workflow.read_exact(f,min(BLOCK,n))
        if sink:sink.write(x)
        if digest:digest.update(x)
        n-=len(x)
        if report:report(len(x))
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--profile',choices=['pc','mobile'],default='pc');args=ap.parse_args()
    profile=args.profile;record=workflow.record(profile)
    if not record:raise RuntimeError('请先完成固件导入')
    if profile=='mobile':raise RuntimeError('手机版准备暂未启用，避免执行未验证的流程')
    source=pathlib.Path(record['path']).resolve(strict=True);before=source.stat()
    if before.st_size!=record['bytes']:raise RuntimeError('已导入固件大小已变动')
    if hash_file(source)!=record['sha256']:raise RuntimeError('已导入固件哈希已变动，重新导入')
    config=json.loads((BASE/'local-config.json').read_text(encoding='utf-8'))
    lab=pathlib.Path(config['lab_root']).resolve();data=lab/'winmony-data'/profile/'partitions'
    if not data.resolve().is_relative_to(lab) or data.drive.upper()!='D:':raise RuntimeError('运行数据必须位于独立 D 盘实验目录')
    data.mkdir(parents=True,exist_ok=True);manifest=data/'verified-images.json'
    overrides=configured_overflow(config)
    if overrides:
        # Do not accidentally duplicate a deliberately split sparse preparation.
        if not manifest.is_file():
            raise RuntimeError("Explicit split storage is configured: run tests/prepare_pc_sparse.py (scan, then --apply)")
        current=json.loads(manifest.read_text(encoding="utf-8"))
        if current.get("source_sha256")!=record["sha256"] or current.get("profile")!=profile:
            raise RuntimeError("Existing split partition manifest mismatch")
        for row in current["images"]:
            p=verify_image_path(data,row,overrides)
            if hash_file(p)!=row["sha256"]:raise RuntimeError("Existing split partition changed: "+row["name"])
        print("VERIFIED_EXISTING_SPLIT_PARTITIONS",len(current["images"]),manifest,flush=True)
        return
    lock=workflow.STATE/'prepare-pc.lock';lock.parent.mkdir(exist_ok=True)
    # Exclusive lock: crashes leave a marker that must be examined rather than duplicated.
    with lock.open('x',encoding='utf-8') as lk:lk.write(str(os.getpid()))
    records=[]
    try:
        with zipfile.ZipFile(source) as z,z.open('update.bin') as f:
            rows=read_table(f,z.getinfo('update.bin').file_size)
            select=[r for r in rows if r[0] in SELECTED and r[1]>0]
            total=sum(n for _,n,_ in select);done=0;last=-1
            reserve=10*1024**3
            if shutil.disk_usage(data).free<total+reserve and not manifest.exists():raise RuntimeError('D 盘需保留至少 10 GiB 空余，空间不足')
            workflow.event('rootfs','in_progress','正在验证并准备鸿蒙 PC 用户态文件系统分区；不包含引导链/TEE',0,total)
            for name,n,expected in rows:
                if name not in SELECTED or n==0:consume(f,n);continue
                dest=data/(name+'.img')
                if dest.exists():
                    if dest.stat().st_size!=n or hash_file(dest)!=expected:raise RuntimeError(f'现有 {name} 分区不一致，不覆盖')
                    consume(f,n);done+=n;records.append({'name':name,'bytes':n,'sha256':expected,'filesystem':filesystem_type(dest),'path':str(dest)});workflow.event('rootfs','in_progress',f'{name} 已校验复用',done,total);continue
                if shutil.disk_usage(data).free<n+reserve:raise RuntimeError('可用空间低于 10 GiB 预留')
                temp=data/(name+'.img.part')
                if temp.exists():raise RuntimeError(f'存在未完成的 {name} 临时文件，请先核对上次任务')
                workflow.event('rootfs','in_progress',f'正在提取 {name} 文件系统镜像',done,total)
                dg=hashlib.sha256()
                def advance(v):
                    nonlocal done,last
                    done+=v;pct=int(done*100/max(1,total))
                    if pct//5 != last: last=pct//5;workflow.event('rootfs','in_progress',f'正在提取 {name} · {done/1e9:.2f}/{total/1e9:.2f} GB',done,total)
                with temp.open('xb') as out:consume(f,n,out,dg,advance);out.flush()
                if temp.stat().st_size!=n or dg.hexdigest()!=expected:raise RuntimeError(f'{name} SHA256 不匹配，保留临时文件')
                fs=filesystem_type(temp)
                os.replace(temp,dest);records.append({'name':name,'bytes':n,'sha256':expected,'filesystem':fs,'path':str(dest)})
                workflow.event('rootfs','in_progress',f'{name} {fs} 镜像哈希与 OTA 分区表一致',done,total)
            if f.read(1):raise RuntimeError('Unexpected trailing data')
        after=source.stat()
        if before.st_size!=after.st_size or before.st_mtime_ns!=after.st_mtime_ns:raise RuntimeError('固件在处理期间发生变化')
        manifest.write_text(json.dumps({'source_sha256':record['sha256'],'profile':profile,'images':records},ensure_ascii=False,indent=2),encoding='utf-8')
        workflow.event('rootfs','in_progress',f'已验证 {len(records)} 个用户态分区镜像；下一步客体挂载与根目录准备，尚未启动鸿蒙',total,total)
        print('VERIFIED_PARTITIONS',len(records),sum(r['bytes'] for r in records),manifest,flush=True)
    except Exception as e:
        workflow.event('rootfs','failed',str(e));raise
    finally:
        if lock.exists() and lock.read_text().strip()==str(os.getpid()):lock.unlink()
if __name__=='__main__':main()
