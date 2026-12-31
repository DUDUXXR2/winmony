"""Build static native Alpine guest bridges against a guest-verified APK sysroot."""
import argparse, hashlib, json, os, pathlib, struct, subprocess, uuid
ROOT=pathlib.Path(__file__).resolve().parents[1]
COMPAT=ROOT/"compat"

def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ("llvm","lab","sysroot"):ap.add_argument("--"+name,type=pathlib.Path,required=True)
    ap.add_argument("--output-dir",type=pathlib.Path,help="Separate artifact directory beneath the lab, never overwrite running bridges")
    a=ap.parse_args(); llvm=a.llvm.resolve(strict=True);lab=a.lab.resolve(strict=True);sysroot=a.sysroot.resolve(strict=True)
    if any(p.drive.upper()!="D:" for p in (llvm,lab,sysroot)):raise RuntimeError("D: paths required")
    manifest=json.loads((sysroot/"winmony-sysroot-verified.json").read_text(encoding="utf-8"))
    if not manifest.get("guest_signature_verified"):raise RuntimeError("Missing actual guest APK verification")
    for name,sha in manifest["files"].items():
        p=(sysroot/name).resolve(strict=True)
        if not p.is_relative_to(sysroot) or digest(p)!=sha:raise RuntimeError("Sysroot file changed: "+name)
    bin=llvm/"bin"; clang=bin/"clang.exe"; lld=bin/"ld.lld.exe"; readobj=bin/"llvm-readobj.exe"
    if not all(p.is_file() for p in (clang,lld,readobj)):raise RuntimeError("Missing LLVM tools")
    dest=(a.output_dir or lab/"runtime-probe").resolve()
    if not dest.is_relative_to(lab) or dest==lab:raise RuntimeError("Output must be under the lab")
    dest.mkdir(parents=True,exist_ok=True)
    build=lab/"build"/("alpine-bridges-"+uuid.uuid4().hex[:12]);build.mkdir(parents=True)
    env=os.environ.copy();env["PATH"]=str(bin)+os.pathsep+env.get("PATH","");env["TEMP"]=env["TMP"]=r"D:\ToolCache\Temp"
    def run(*args):subprocess.run([str(x) for x in args],check=True,cwd=build,env=env)
    library=sysroot/"usr/lib"
    builtins=library/"gcc/aarch64-alpine-linux-musl/15.2.0/libgcc.a"
    if not builtins.is_file():raise RuntimeError("Missing guest-verified official libgcc static builtins")
    spec={"guest_display_bridge.c":"guest-display-bridge","guest_input_bridge.c":"guest-input-bridge","guest_elf_vdi_symbols.c":"guest-vdi-elf-symbols","guest_virtgpu_capabilities.c":"guest-virtgpu-capabilities","guest_fscrypt_v1_probe.c":"guest-fscrypt-v1-probe","guest_fscrypt_policy_report.c":"guest-fscrypt-policy-report","guest_render_fault_probe.c":"guest-render-fault-probe"}
    outputs={}
    for source,out in spec.items():
        obj=build/(out+".o");exe=build/out
        run(clang,"-target","aarch64-linux-musl","--sysroot="+str(sysroot),"-isystem",sysroot/"usr/include","-std=gnu11","-O2","-mno-outline-atomics","-fno-pic","-c",COMPAT/source,"-o",obj)
        run(lld,"-m","aarch64linux","-static","-o",exe,library/"crt1.o",library/"crti.o",obj,"-L"+str(library),"--start-group","-lc","-lm","-lpthread","-ldl",builtins,"--end-group",library/"crtn.o")
        raw=exe.read_bytes()[:64]
        if raw[:6]!=b"\x7fELF\x02\x01" or struct.unpack_from("<HH",raw,16)!=(2,183):raise RuntimeError("Not ELF64 AArch64 static executable")
        header=subprocess.check_output([str(readobj),"--file-headers","--program-headers",str(exe)],env=env,text=True,errors="replace")
        if "PT_INTERP" in header:raise RuntimeError("Unexpected dynamic interpreter")
        final=dest/out
        if final.exists():raise RuntimeError("Existing bridge not overwritten: "+str(final))
        import shutil
        shutil.copy2(exe,final);outputs[out]={"sha256":digest(exe),"source_sha256":digest(COMPAT/source)}
        print("ALPINE_BRIDGE_ELF_VERIFIED",out,outputs[out]["sha256"],flush=True)
    (build/"build-receipt.json").write_text(json.dumps({"outputs":outputs,"guest_execution_verified":False},indent=2)+"\n",encoding="utf-8")
    return 0

if __name__=="__main__":raise SystemExit(main())
