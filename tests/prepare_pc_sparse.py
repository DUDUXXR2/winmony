"""Optional lossless NTFS sparse provisioning for verified original firmware.

Default mode scans only. --apply requires the matching plan and preserves 10 GiB
free space plus an additional allocation margin. It never modifies original OTA,
never silently falls back to full allocation, and validates the materialized
partition SHA256 by rereading the actual sparse file before making it available.
"""
from __future__ import annotations
import argparse, ctypes, hashlib, json, os, pathlib, shutil, sys, zipfile
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import prepare,workflow
from partition_paths import configured_overflow, location
PAGE=64*1024
ZERO=bytes(PAGE)
RESERVE=10*1024**3
MARGIN=512*1024**2

def blocks(data):
    for off in range(0,len(data),PAGE):
        block=data[off:off+PAGE]
        yield block,block==ZERO[:len(block)]

def allocation_bound(data):
    return sum(PAGE for block,empty in blocks(data) if not empty)

class SparseWriter:
    def __init__(self,file):
        if os.name!="nt":raise RuntimeError("NTFS sparse mode requires Windows")
        import msvcrt
        self.file=file;self.size=0
        k=ctypes.WinDLL("kernel32",use_last_error=True)
        ioctl=k.DeviceIoControl
        ioctl.argtypes=[ctypes.c_void_p,ctypes.c_ulong,ctypes.c_void_p,ctypes.c_ulong,ctypes.c_void_p,ctypes.c_ulong,ctypes.POINTER(ctypes.c_ulong),ctypes.c_void_p]
        ioctl.restype=ctypes.c_int
        done=ctypes.c_ulong()
        if not ioctl(msvcrt.get_osfhandle(file.fileno()),0x900C4,None,0,None,0,ctypes.byref(done),None):
            raise OSError(ctypes.get_last_error(),"FSCTL_SET_SPARSE failed; no dense fallback")
    def write(self,data):
        for block,empty in blocks(data):
            if empty:self.file.seek(len(block),1)
            else:self.file.write(block)
        self.size+=len(data)
    def finish(self):
        self.file.truncate(self.size);self.file.flush();os.fsync(self.file.fileno())

def configured():
    record=workflow.record("pc")
    if not record or not record.get("known_sample"):raise RuntimeError("Known verified PC firmware required")
    source=pathlib.Path(record["path"]).resolve(strict=True)
    if source.drive.upper()!="D:" or source.stat().st_size!=record["bytes"]:raise RuntimeError("Unexpected source")
    if prepare.hash_file(source)!=record["sha256"]:raise RuntimeError("Original firmware digest changed")
    cfg=json.loads((ROOT/"local-config.json").read_text(encoding="utf-8"))
    lab=pathlib.Path(cfg["lab_root"]).resolve(strict=True)
    if lab.drive.upper()!="D:":raise RuntimeError("D: lab required")
    return record,source,lab

def scan(record,source,lab):
    rows_out=[];before=source.stat()
    with zipfile.ZipFile(source) as z,z.open("update.bin") as f:
        rows=prepare.read_table(f,z.getinfo("update.bin").file_size)
        for name,n,expected in rows:
            if name not in prepare.SELECTED or n==0:
                prepare.consume(f,n);continue
            dg=hashlib.sha256();remaining=n;size=0
            while remaining:
                data=workflow.read_exact(f,min(prepare.BLOCK,remaining));remaining-=len(data)
                dg.update(data);size+=allocation_bound(data)
            if dg.hexdigest()!=expected:raise RuntimeError("Partition digest mismatch: "+name)
            rows_out.append({"name":name,"bytes":n,"sha256":expected,"allocation_upper_bound":size})
            print("SPARSE_PLAN",name,"logical",n,"allocated upper",size,flush=True)
        if f.read(1):raise RuntimeError("Unexpected trailing bytes")
    after=source.stat()
    if (after.st_size,after.st_mtime_ns)!=(before.st_size,before.st_mtime_ns):raise RuntimeError("Original firmware changed")
    plan={"source_sha256":record["sha256"],"source_bytes":record["bytes"],"page_bytes":PAGE,"partitions":rows_out}
    plan["total_logical_bytes"]=sum(x["bytes"] for x in rows_out)
    plan["allocation_upper_bound"]=sum(x["allocation_upper_bound"] for x in rows_out)
    path=lab/"pc-sparse-space-plan.json";tmp=lab/"pc-sparse-space-plan.tmp"
    tmp.write_text(json.dumps(plan,indent=2)+"\n",encoding="utf-8");os.replace(tmp,path)
    print("SPARSE_PLAN_VERIFIED",path,plan["allocation_upper_bound"],flush=True)
    return plan

def apply(record,source,lab,plan):
    if plan.get("page_bytes")!=PAGE or plan.get("source_sha256")!=record["sha256"] or plan.get("source_bytes")!=record["bytes"]:raise RuntimeError("Plan does not match verified source")
    planned=plan["partitions"]
    if len({r["name"] for r in planned})!=len(planned):raise RuntimeError("Duplicate sparse plan entries")
    estimates={r["name"]:r for r in planned}
    root=lab/"winmony-data/pc/partitions";root.mkdir(parents=True,exist_ok=True)
    if not root.resolve().is_relative_to(lab):raise RuntimeError("Partition directory escapes lab")
    manifest=root/"verified-images.json"
    if manifest.exists():raise RuntimeError("Manifest already exists; verify rather than overwrite")
    overrides=configured_overflow()
    lock=workflow.STATE/"prepare-pc.lock";lock.parent.mkdir(exist_ok=True)
    with lock.open("x",encoding="utf-8") as f:f.write(str(os.getpid()))
    before=source.stat();records=[]
    try:
        with zipfile.ZipFile(source) as z,z.open("update.bin") as f:
            rows=prepare.read_table(f,z.getinfo("update.bin").file_size)
            selected=[r for r in rows if r[0] in prepare.SELECTED and r[1]>0]
            if set(estimates)!={r[0] for r in selected}:raise RuntimeError("Plan partitions differ")
            remaining_alloc={}
            locations={}
            for name,n,expected in selected:
                e=estimates[name];b=e["allocation_upper_bound"]
                if e.get("bytes")!=n or e.get("sha256")!=expected or not isinstance(b,int) or b<0 or b>((n+PAGE-1)//PAGE)*PAGE or b%PAGE:raise RuntimeError("Invalid plan entry")
                output=location(root,name,overrides)
                locations[name]=output
                volume=output.anchor
                if not output.exists():remaining_alloc[volume]=remaining_alloc.get(volume,0)+b
            def check_space():
                for volume,need in remaining_alloc.items():
                    if shutil.disk_usage(volume).free<need+RESERVE+MARGIN:raise RuntimeError("Not enough reserved space on "+volume)
            check_space()
            for name,n,expected in rows:
                if name not in estimates:prepare.consume(f,n);continue
                output=locations[name]
                if output.exists():
                    if output.stat().st_size!=n or prepare.hash_file(output)!=expected:raise RuntimeError("Existing output mismatch: "+name)
                    fs=prepare.filesystem_type(output);prepare.consume(f,n)
                else:
                    check_space()
                    temp=output.with_suffix(".img.sparse-part")
                    if temp.exists():raise RuntimeError("Incomplete sparse output preserved: "+name)
                    dg=hashlib.sha256();left=n;allocated=0
                    print("SPARSE_PREPARE",name,n,flush=True)
                    with temp.open("xb") as out:
                        sink=SparseWriter(out)
                        while left:
                            data=workflow.read_exact(f,min(prepare.BLOCK,left));left-=len(data)
                            allocated+=allocation_bound(data)
                            if allocated>estimates[name]["allocation_upper_bound"]:raise RuntimeError("Plan allocation estimate changed")
                            dg.update(data);sink.write(data)
                        sink.finish()
                    if dg.hexdigest()!=expected or temp.stat().st_size!=n or prepare.hash_file(temp)!=expected:raise RuntimeError("Sparse output digest/length mismatch")
                    fs=prepare.filesystem_type(temp)
                    if shutil.disk_usage(output.parent).free<RESERVE:raise RuntimeError("Volume reserve exceeded")
                    os.rename(temp,output);remaining_alloc[output.anchor]-=estimates[name]["allocation_upper_bound"]
                    print("SPARSE_PARTITION_VERIFIED",name,fs,expected,flush=True)
                records.append({"name":name,"bytes":n,"sha256":expected,"filesystem":fs,"path":str(output)})
            if f.read(1):raise RuntimeError("Unexpected trailing bytes")
        after=source.stat()
        if (after.st_size,after.st_mtime_ns)!=(before.st_size,before.st_mtime_ns):raise RuntimeError("Original source changed")
        manifest.write_text(json.dumps({"source_sha256":record["sha256"],"profile":"pc","images":records},indent=2),encoding="utf-8")
        workflow.event("rootfs","in_progress","Verified sparse userland partition copies; actual guest not booted.")
        print("VERIFIED_SPARSE_PARTITIONS",len(records),manifest,flush=True)
    finally:
        if lock.exists() and lock.read_text().strip()==str(os.getpid()):lock.unlink()

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--apply",action="store_true");a=ap.parse_args()
    record,source,lab=configured()
    if a.apply:apply(record,source,lab,json.loads((lab/"pc-sparse-space-plan.json").read_text(encoding="utf-8")))
    else:scan(record,source,lab)
    return 0
if __name__=="__main__":raise SystemExit(main())
