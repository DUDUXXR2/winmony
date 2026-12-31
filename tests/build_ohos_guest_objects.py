"""Compile actual Winmony guest-side objects; never synthesize libraries or link fake APIs."""
from pathlib import Path
import argparse, hashlib, json, os, shutil, subprocess, uuid
ROOT=Path(__file__).resolve().parents[1]
COMPAT=ROOT/"compat"
UPSTREAM_COMMIT="b7e88d859e94d6b81061b69446455853a91a6993"
VULKAN_COMMIT="d127ce31b3130272728026526fe75035dfe7829d"
HUKS_COMMIT="334b31453086b90ebe8ab70cc8d9e90cd6694149"

def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ("llvm","lab","sysroot","droidmony","vulkan","huks","git"):ap.add_argument("--"+name,type=Path,required=True)
    a=ap.parse_args()
    paths={k:v.resolve(strict=True) for k,v in vars(a).items()}
    if any(p.drive.upper()!="D:" for p in paths.values()):raise RuntimeError("D: only")
    llvm=paths["llvm"];lab=paths["lab"];sysroot=paths["sysroot"]
    upstream=paths["droidmony"];vulkan=paths["vulkan"];huks=paths["huks"];git=paths["git"]
    env=os.environ.copy();env["TEMP"]=env["TMP"]=r"D:\ToolCache\Temp";env["PATH"]=str(llvm/"bin")+os.pathsep+env.get("PATH","")
    for repo,expected in ((upstream,UPSTREAM_COMMIT),(vulkan,VULKAN_COMMIT),(huks,HUKS_COMMIT)):
        got=subprocess.check_output([str(git),"-C",str(repo),"rev-parse","HEAD"],env=env,text=True).strip()
        if got!=expected:raise RuntimeError("Unexpected pinned repository: "+str(repo))
        if subprocess.check_output([str(git),"-C",str(repo),"status","--porcelain"],env=env,text=True).strip():raise RuntimeError("Candidate dependency worktree is modified")
    manifest=json.loads((sysroot/"winmony-sysroot-verified.json").read_text(encoding="utf-8"))
    if not manifest.get("guest_signature_verified"):raise RuntimeError("Missing actual guest APK signature verification")
    for name,digest in manifest["files"].items():
        p=(sysroot/name).resolve(strict=True)
        if not p.is_relative_to(sysroot) or sha(p)!=digest:raise RuntimeError("Sysroot file changed: "+name)
    build=lab/"build"/("ohos-objects-"+uuid.uuid4().hex[:12]);build.mkdir(parents=True)
    bin=llvm/"bin";clang=bin/"clang.exe";cxx=bin/"clang++.exe";readobj=bin/"llvm-readobj.exe"
    resource=Path(subprocess.check_output([str(clang),"-print-resource-dir"],env=env,text=True).strip())/"include"
    huks_inc=build/"candidate-headers/huks";huks_inc.mkdir(parents=True)
    for p in (huks/"interfaces/kits/c/include").glob("*.h"):shutil.copy2(p,huks_inc/p.name)
    cbase=["-target","aarch64-linux-musl","-nostdinc","-isystem",str(resource),"-isystem",str(sysroot/"usr/include"),"-O2","-fPIC","-mno-outline-atomics","-fno-stack-protector"]
    cppbase=cbase+["-nostdinc++","-I"+str(upstream/"drivers"),"-I"+str(upstream/"protocol"),"-march=armv8.2-a","-fno-exceptions","-fno-rtti","-fno-threadsafe-statics","-fvisibility=hidden","-std=c++20","-DSYSTEM_NEW","-fno-sized-deallocation"]
    vkflags=cbase+["-std=gnu11","-I"+str(vulkan/"include"),"-I"+str(COMPAT/"generated")]
    jobs=[
        ("display-composer",cxx,cppbase,ROOT/"third_party/droidmony-display/composer-winmony.cc"),
        ("display-buffer",cxx,cppbase,upstream/"drivers/display/gralloc.cc"),
        ("external-vulkan-loader",clang,vkflags,COMPAT/"guest_vulkan_direct_loader_external_trace.c"),
        ("vulkan-icd-trace",clang,vkflags,COMPAT/"guest_vulkan_icd_trace.c"),
        ("swiftshader-v12-probe",clang,vkflags,COMPAT/"guest_swiftshader_v12_probe.c"),
        ("external-native-api-probe",clang,vkflags,COMPAT/"guest_vulkan_external_native_api_probe.c"),
        ("huks-ndk-probe-v2",clang,cbase+["-std=gnu11","-I"+str(huks_inc.parent)],COMPAT/"guest_huks_ndk_probe_v2.c"),
    ]
    result={}
    for name,compiler,flags,source in jobs:
        obj=build/(name+".o");log=build/(name+".compile.log")
        with log.open("wb") as f:
            rc=subprocess.run([str(compiler),*flags,"-c",str(source),"-o",str(obj)],cwd=build,env=env,stdout=f,stderr=subprocess.STDOUT).returncode
        result[name]={"compile_rc":rc,"log":str(log),"source_sha256":sha(source)}
        if rc==0:
            info=subprocess.check_output([str(readobj),"--file-headers",str(obj)],env=env,text=True,errors="replace")
            if "AARCH64" not in info.upper():raise RuntimeError("Unexpected object architecture "+name)
            result[name]["object_sha256"]=sha(obj)
            print("OHOS_OBJECT_VERIFIED",name,result[name]["object_sha256"],flush=True)
        else:print("OHOS_OBJECT_COMPILE_FAILED",name,log,flush=True)
    (build/"objects-receipt.json").write_text(json.dumps({"upstream":UPSTREAM_COMMIT,"vulkan_candidate":VULKAN_COMMIT,"huks_candidate":HUKS_COMMIT,"jobs":result,"linked":False,"guest_execution_verified":False},indent=2)+"\n",encoding="utf-8")
    print("OBJECT_BUILD",build,flush=True)
    return 0 if all(x["compile_rc"]==0 for x in result.values()) else 2

if __name__=="__main__":raise SystemExit(main())
