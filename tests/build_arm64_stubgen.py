"""Build the existing ARM64 libc syscall-stub generator for the verified runtime entry."""
from pathlib import Path
import argparse, os, re, struct, subprocess, uuid, hashlib
ROOT=Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--llvm",type=Path,required=True);p.add_argument("--lab",type=Path,required=True);a=p.parse_args()
 llvm=a.llvm.resolve(strict=True);lab=a.lab.resolve(strict=True)
 if llvm.drive.upper()!="D:" or lab.drive.upper()!="D:":raise RuntimeError("D: only")
 dest=lab/"runtime-probe"
 entry=int((dest/"msh-spm-bootstrap.entry").read_text().strip(),16)
 source=ROOT/"compat/arm64-libc-stubgen.cc"
 expected=re.search(r"const u64 rtentry=(0x[0-9a-f]+)ull",source.read_text(encoding="utf-8"))
 if expected is None or int(expected.group(1),16)!=entry:raise RuntimeError("Verified runtime entry and stub ABI constant differ")
 build=lab/"build"/("stubgen-"+uuid.uuid4().hex[:12]);build.mkdir(parents=True)
 b=llvm/"bin";env=os.environ.copy();env["TEMP"]=env["TMP"]=r"D:\ToolCache\Temp";env["PATH"]=str(b)+os.pathsep+env.get("PATH","")
 def run(*args):subprocess.run([str(x) for x in args],cwd=build,env=env,check=True)
 flags=["-target","aarch64-linux-gnu","-ffreestanding","-fno-stack-protector","-fno-exceptions","-fno-rtti","-fno-pic","-fno-threadsafe-statics","-fno-asynchronous-unwind-tables","-mgeneral-regs-only","-mno-outline-atomics","-O2","-std=c++20"]
 run(b/"clang++.exe",*flags,"-I"+str(ROOT/"third_party/droidmony-runtime"),"-c",source,"-o",build/"stubgen.o")
 run(b/"clang.exe","-target","aarch64-linux-gnu","-c",ROOT/"compat/arm64-libc-stubgen.S","-o",build/"entry.o")
 out=build/"libc-stubgen";run(b/"ld.lld.exe","-static","-z","separate-code","-o",out,build/"entry.o",build/"stubgen.o")
 raw=out.read_bytes()
 if raw[:6]!=b"\x7fELF\x02\x01" or struct.unpack_from("<HH",raw,16)!=(2,183):raise RuntimeError("Unexpected stubgen ELF")
 final=dest/out.name
 if final.exists():raise RuntimeError("Existing stubgen not overwritten")
 import shutil
 shutil.copy2(out,final)
 print("STUBGEN_ELF_VERIFIED",final,hashlib.sha256(raw).hexdigest(),hex(entry),flush=True)
 return 0
if __name__=="__main__":raise SystemExit(main())
