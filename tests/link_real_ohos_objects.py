"""Link verified candidate objects only against actual locally exported firmware ELF libraries."""
import argparse,hashlib,json,os,pathlib,re,shutil,struct,subprocess,uuid
ROOT=pathlib.Path(__file__).resolve().parents[1]

def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def elf(p,kind):
    with p.open("rb") as f:h=f.read(64)
    if h[:6]!=b"\x7fELF\x02\x01" or struct.unpack_from("<HH",h,16)!=(kind,183):raise RuntimeError("Not expected ELF64 AArch64: "+str(p))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ("llvm","lab","sysroot","objects","export"):ap.add_argument("--"+key,type=pathlib.Path,required=True)
    a=ap.parse_args();paths={k:v.resolve(strict=True) for k,v in vars(a).items()}
    if any(p.drive.upper()!="D:" for p in paths.values()):raise RuntimeError("D: only")
    llvm=paths["llvm"];lab=paths["lab"];sysroot=paths["sysroot"];objs=paths["objects"];ex=paths["export"]
    export=json.loads((ex/"verified-export.json").read_text(encoding="utf-8"))
    record=json.loads((ROOT/".local-state/firmware-pc.json").read_text(encoding="utf-8"))
    if not record.get("known_sample") or record["sha256"]!=export["source_sha256"]:raise RuntimeError("Unverified firmware source")
    files={}
    for rel,sha in export["files"].items():
        p=(ex/"libs"/rel).resolve(strict=True)
        if not p.is_relative_to((ex/"libs").resolve()) or digest(p)!=sha:raise RuntimeError("Export changed: "+rel)
        files[rel]=p
    object_record=json.loads((objs/"objects-receipt.json").read_text(encoding="utf-8"))["jobs"]
    for name,r in object_record.items():
        if r.get("compile_rc")!=0:continue
        p=objs/(name+".o")
        if digest(p)!=r["object_sha256"]:raise RuntimeError("Object changed: "+name)
        elf(p,1)
    env=os.environ.copy();env["TEMP"]=env["TMP"]=r"D:\ToolCache\Temp";env["PATH"]=str(llvm/"bin")+os.pathsep+env.get("PATH","")
    b=llvm/"bin";lld=b/"ld.lld.exe";nm=b/"llvm-nm.exe";readobj=b/"llvm-readobj.exe"
    build=lab/"build"/("ohos-link-"+uuid.uuid4().hex[:12]);build.mkdir(parents=True)
    dest=lab/"runtime-probe";results={}
    def choose(names,require=None):
        candidates=[(rel,p) for rel,p in files.items() if p.name in names]
        if require:
            accepted=[]
            for rel,p in candidates:
                elf(p,3)
                symbols=subprocess.check_output([str(nm),"-D","--defined-only","--format=posix",str(p)],env=env,text=True,errors="replace")
                nameset={line.split()[0].split("@")[0] for line in symbols.splitlines() if line.split()}
                if require.issubset(nameset):accepted.append((rel,p))
            candidates=accepted
        if not candidates:raise RuntimeError("No original library providing "+str(names))
        def rank(item):
            rel,p=item
            return (names.index(p.name),0 if rel.startswith("system/") else 1,rel.count("/"),rel)
        candidates.sort(key=rank)
        chosen=candidates[0][1];elf(chosen,3)
        return chosen
    libc=choose(("ld-musl-aarch64.so.1","libc.so"))
    def needed_huks():
        names=subprocess.check_output([str(nm),"--undefined-only","--format=posix",str(objs/"huks-ndk-probe-v2.o")],env=env,text=True)
        return {line.split()[0] for line in names.splitlines() if line.startswith("OH_Huks_")}
    def verify_output(p,shared):
        # PIE executables and normal shared libraries are both ET_DYN.
        elf(p,3)
        text=subprocess.check_output([str(readobj),"--file-headers","--program-headers","--dynamic-table",str(p)],env=env,text=True,errors="replace")
        if shared and "PT_INTERP" in text:raise RuntimeError("Unexpected shared library interpreter")
        if not shared and "PT_INTERP" not in text:raise RuntimeError("Missing PIE dynamic interpreter")
        return text
    specs=[
       ("display-composer","libdisplay_composer_vdi_impl.z.so",True,"display"),
       ("display-buffer","libdisplay_buffer_vdi_impl.z.so",True,"display"),
       ("external-vulkan-loader","libwinmony-vulkan-external-trace.so",True,"libc"),
       ("vulkan-icd-trace","vulkan.winmony-trace.so",True,"libc"),
       ("swiftshader-v12-probe","guest-swiftshader-v12-probe",False,"libc"),
       ("external-native-api-probe","guest-vulkan-external-native-api-probe",False,"libc"),
       ("huks-ndk-probe-v2","guest-huks-ndk-probe-v2",False,"huks"),
    ]
    for name,out,shared,need in specs:
        log=build/(name+".link.log")
        try:
            if object_record.get(name,{}).get("compile_rc")!=0:raise RuntimeError("Object was not compiled")
            obj=objs/(name+".o");output=build/out
            libs=[libc]
            if need=="display":libs += [choose(("libhilog.so",)),choose(("libc++.so",))]
            elif need=="huks":
                require=needed_huks()
                if not require:raise RuntimeError("Missing actual required HUKS symbols")
                libs+=[choose(("libhuks_ndk.z.so","libhuks_ndk.so","libhuks_ndk_api.z.so","libhuks.z.so"),require)]
            flags=["-m","aarch64linux","--no-undefined","--allow-shlib-undefined","-z","max-page-size=16384"]
            if shared:flags+=["-shared","-Bsymbolic","--eh-frame-hdr","-soname",out]
            else:flags+=["-pie","-dynamic-linker","/lib/ld-musl-aarch64.so.1"]
            crts=[] if shared else [sysroot/"usr/lib/Scrt1.o",sysroot/"usr/lib/crti.o"]
            end=[] if shared else [sysroot/"usr/lib/crtn.o"]
            command=[str(lld),*flags,"-o",str(output),*[str(p) for p in crts],str(obj),*[str(p) for p in libs],*[str(p) for p in end]]
            with log.open("wb") as f:
                rc=subprocess.run(command,cwd=build,env=env,stdout=f,stderr=subprocess.STDOUT).returncode
            if rc:raise RuntimeError("linker returned "+str(rc))
            details=verify_output(output,shared)
            (build/(name+".elf.txt")).write_text(details,encoding="utf-8")
            final=dest/out
            if final.exists():raise RuntimeError("Existing guest file not overwritten: "+out)
            shutil.copy2(output,final)
            results[name]={"linked":True,"sha256":digest(output),"firmware_libs":[str(p.relative_to(ex/"libs")) for p in libs]}
            print("OHOS_LINK_VERIFIED",out,results[name]["sha256"],flush=True)
        except Exception as e:
            results[name]={"linked":False,"reason":str(e),"log":str(log)}
            print("OHOS_LINK_FAILED",name,str(e),flush=True)
    (build/"link-receipt.json").write_text(json.dumps({"firmware_sha256":record["sha256"],"objects":str(objs),"results":results,"guest_execution_verified":False},indent=2)+"\n",encoding="utf-8")
    print("OHOS_LINK_BUILD",build,flush=True)
    return 0 if all(r["linked"] for r in results.values()) else 2
if __name__=="__main__":raise SystemExit(main())
