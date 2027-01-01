"""Build the pinned, freestanding Droidmony runtime with a portable LLVM toolchain."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import pathlib
import re
import struct
import subprocess

ROOT=pathlib.Path(__file__).resolve().parents[1]
SOURCE=ROOT/"third_party/droidmony-runtime"
FLAGS=["-target","aarch64-linux-gnu","-ffreestanding","-fno-stack-protector","-fno-exceptions",
       "-fno-rtti","-fno-threadsafe-statics","-fno-pic","-fno-asynchronous-unwind-tables",
       "-mgeneral-regs-only","-mno-outline-atomics","-O2","-std=c++20","-Wall","-Wno-unused","-Wno-parentheses"]
UNITS=("main","sys","filter","dev","arena","binder","net")

def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def elf_check(path,symbols):
    with path.open("rb") as f:header=f.read(64)
    if header[:6]!=b"\x7fELF\x02\x01":raise RuntimeError("Expected little-endian ELF64")
    kind,machine=struct.unpack_from("<HH",header,16)
    if kind!=2 or machine!=183:raise RuntimeError("Expected AArch64 executable")
    rt=[m.group(1) for m in re.finditer(r"(?m)^rt_entry\s+\S\s+([0-9a-fA-F]+)(?:\s+\S+)?\s*$",symbols)]
    if len(rt)!=1:raise RuntimeError("Expected one rt_entry symbol")
    return int(rt[0],16)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--llvm",type=pathlib.Path,required=True)
    p.add_argument("--lab",type=pathlib.Path,required=True)
    p.add_argument("--trace-bms",action="store_true",help="Compile read-only syscall/signal diagnostic runtime, leaving the baseline untouched")
    p.add_argument("--trace-storage",action="store_true",help="Additional metadata-only file/fscrypt ioctl diagnostics")
    p.add_argument("--trace-account-owner",action="store_true",help="Experimental upstream directory ownership mapping for verified storage categories")
    p.add_argument("--trace-profile-owner",action="store_true",help="Build the isolated original main profile-owner runtime with scoped account DB observations")
    p.add_argument("--output-dir",type=pathlib.Path,help="Separate candidate directory under the lab")
    p.add_argument("--installs-cwd",action="store_true",help="Check original installs service working directory on a separate profile-owner candidate")
    a=p.parse_args()
    if a.installs_cwd and not (a.trace_profile_owner and a.output_dir):
        raise RuntimeError("Requires profile-owner trace and separate output directory")
    if a.trace_profile_owner and (not a.trace_bms or a.trace_storage or a.trace_account_owner):raise RuntimeError("Profile owner requires only BMS trace")
    llvm=a.llvm.resolve(strict=True); lab=a.lab.resolve(strict=True)
    if llvm.drive.upper()!="D:" or lab.drive.upper()!="D:":raise RuntimeError("D: paths required")
    bin=llvm/"bin"; clang=bin/"clang.exe"; cxx=bin/"clang++.exe"; lld=bin/"ld.lld.exe"; readobj=bin/"llvm-readobj.exe"; nm=bin/"llvm-nm.exe"
    for tool in (clang,cxx,lld,readobj,nm):
        if not tool.is_file():raise RuntimeError("Missing tool: "+str(tool))
    dest=(a.output_dir or lab/"runtime-probe").resolve()
    if not dest.is_relative_to(lab) or dest==lab:raise RuntimeError("Runtime output must be under lab")
    dest.mkdir(parents=True,exist_ok=True)
    from uuid import uuid4
    build=lab/"build"/("runtime-"+uuid4().hex[:12]); build.mkdir(parents=True,exist_ok=False)
    env=os.environ.copy(); env["PATH"]=str(bin)+os.pathsep+env.get("PATH",""); env["TEMP"]=env["TMP"]=r"D:\ToolCache\Temp"
    def run(*args):
        subprocess.run([str(x) for x in args],cwd=build,env=env,check=True)
    def output(*args):
        return subprocess.check_output([str(x) for x in args],cwd=build,env=env,text=True,errors="replace")
    version=output(clang,"--version"); print(version,flush=True)
    trace_source=ROOT/"compat/guest_bms_trace.cc"
    for unit in UNITS:
        source=trace_source if (a.trace_bms or a.trace_storage or a.trace_account_owner) and unit=="sys" else SOURCE/(unit+".cc")
        extra=["-DWINMONY_STORAGE_TRACE"] if (a.trace_storage or a.trace_account_owner) and unit=="sys" else []
        if a.trace_account_owner and unit=="sys":extra.append("-DWINMONY_ACCOUNT_OWNER")
        if a.trace_profile_owner and unit=="sys":extra.append("-DWINMONY_PROFILE_OWNER")
        if a.installs_cwd and unit in ("main","sys"):extra.append("-DWINMONY_INSTALLS_CWD")
        run(cxx,*FLAGS,*extra,"-c",source,"-o",build/(unit+".o"))
    run(clang,"-target","aarch64-linux-gnu","-c",SOURCE/"entry.S","-o",build/"entry.o")
    binary=build/("msh-account-owner" if a.trace_account_owner else "msh-storage-trace" if a.trace_storage else "msh-bms-owner" if a.trace_profile_owner else "msh-bms-trace" if a.trace_bms else "msh-spm-bootstrap")
    run(lld,"-static","--image-base=0x2000000000","-z","separate-code","-o",binary,build/"entry.o",*[build/(u+".o") for u in UNITS])
    headers=output(readobj,"--file-headers","--program-headers",binary); symbols=output(nm,"--defined-only","--format=posix",binary)
    if "PT_INTERP" in headers:raise RuntimeError("Unexpected dynamic interpreter")
    entry=elf_check(binary,symbols)
    if entry!=0x2000010000:raise RuntimeError("Unexpected runtime symbol address")
    receipt={"compiler":version.splitlines()[0],"binary_sha256":sha(binary),"rt_entry":hex(entry),
             "source_sha256":{f.name:sha(f) for f in sorted(SOURCE.iterdir()) if f.suffix in (".cc",".h",".S")},
             "installs_cwd":a.installs_cwd,"guest_execution_verified":False,"trace_bms":a.trace_bms,"trace_storage":a.trace_storage,"trace_account_owner":a.trace_account_owner,"trace_profile_owner":a.trace_profile_owner}
    if a.trace_bms or a.trace_storage or a.trace_account_owner:receipt["diagnostic_source_sha256"]=sha(trace_source)
    final=dest/binary.name
    if final.exists():raise RuntimeError("Existing runtime not overwritten; inspect "+str(binary))
    import shutil
    shutil.copy2(binary,final)
    (dest/(binary.name+".entry")).write_text(hex(entry)+"\n",encoding="ascii")
    (build/"elf.txt").write_text(headers+"\n"+symbols,encoding="utf-8")
    (build/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print("RUNTIME_BUILD_ELF_VERIFIED",final,receipt["binary_sha256"],hex(entry),flush=True)
    return 0

if __name__=="__main__":raise SystemExit(main())
