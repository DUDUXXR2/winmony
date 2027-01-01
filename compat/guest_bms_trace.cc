// AGPL-3.0. Diagnostic translation unit, built in place of sys.cc only for --trace-bms.
#define rt_sys upstream_rt_sys
#include "../third_party/droidmony-runtime/sys.cc"
#undef rt_sys

#ifdef WINMONY_PROFILE_OWNER
// Experimental subset of Droidmony b742b6f3 directory ownership, snapshot only.
// Verify the resolved descriptor before accessing an xattr, including for *at calls.
static i64 profile_owner(u64 *x, i64 rc) {
    const u64 nr = x[8];
    const bool by_fd = nr == 55 || nr == 80;
    const bool write = nr == 54 || nr == 55;
    if (rc || (!write && nr != 79 && nr != 80)) return rc;
    St *st = write ? nullptr : (St *)x[by_fd ? 1 : 2];
    if (st && (st->mode & 0170000) != 0040000) return rc;
    i64 fd = x[0];
    if (!by_fd) {
        const char *p = (const char *)x[1];
        if (!p || !(profile_path(p) || (fd >= 0 && *p != '/' && fd_is_profile(fd,p)))) return rc;
        Path path;
        if (tr(p, path)) return rc;
        fd = sc(N_openat, x[0], (u64)path.p, 0x80000 | 0x8000 | 0x4000);
        if (fd < 0) return write ? fd : rc;
    }
    alignas(8) u8 buf[128];
    St *actual = (St *)buf;
    if (!sc(N_fstat,fd,(u64)buf) && (actual->mode & 0170000) == 0040000 &&
        actual->uid == real_uid() && fd_is_profile(fd) &&
        (!st || (actual->ino == st->ino && actual->dev == st->dev))) {
        static const char key[] = "user.droidmony.owner";
        u32 pair[2] = {};
        i64 n = sc(10,fd,(u64)key,(u64)pair,8); // fgetxattr
        if (write && (n == -61 || n == 8)) {
            u32 uid = x[by_fd ? 1 : 2], gid = x[by_fd ? 2 : 3];
            if (uid != ~0u) pair[0] = uid;
            if (gid != ~0u) pair[1] = gid;
            rc = sc(7,fd,(u64)key,(u64)pair,8,0); // fsetxattr
        } else if (write) rc = n < 0 ? n : -5;
        else if (n == 8) { st->uid = pair[0]; st->gid = pair[1]; }
    }
    if (!by_fd) sc(N_close,fd);
    return rc;
}
#endif

#ifdef WINMONY_STORAGE_TRACE
// Read-only, metadata-only observation. Never record names, buffers, key IDs or token material.
static bool storage_under(const char *p,const char *prefix) {
    if(!p)return false; int n=strlen(prefix); return pre(p,prefix)&&(!p[n]||p[n]=='/');
}
static const char *storage_scope(const char *p) {
    if(storage_under(p,"/data/service/el2")||storage_under(p,"/data/storage/el2"))return "el2";
    if(storage_under(p,"/data/service/el3")||storage_under(p,"/data/storage/el3"))return "el3";
    if(storage_under(p,"/data/service/el4")||storage_under(p,"/data/storage/el4"))return "el4";
    if(storage_under(p,"/data/service/el1/public/huks_service")||storage_under(p,"/data/data/huks_service"))return "huks-store";
    if(storage_under(p,"/data/chipset/el1/public/userauth"))return "userauth-store";
    if(storage_under(p,"/data/service/el1/public/account"))return "account-store";
    if(storage_under(p,"/data/service/el1/public/storage_daemon")||storage_under(p,"/data/service/el1/public/storage_manager"))return "storage-service";
    return nullptr;
}
static const char *storage_fd_scope(i64 fd,const char *relative=nullptr) {
    if(relative&&*relative=='/')return storage_scope(relative);
    if(fd<0)return nullptr;
    char link[48]="/proc/self/fd/",path[512]; *num(link+14,(u64)fd)=0;
    i64 n=sc(N_readlinkat,-100,(u64)link,(u64)path,500);
    if(n<=0||n>500)return nullptr;path[n]=0;
    n=back(path,n);if(n<=0||n>500)return nullptr;path[n]=0;
    if(relative&&*relative){int l=strlen(relative);if(n+l+2>=512)return nullptr;if(path[n-1]!='/')path[n++]='/';memcpy(path+n,relative,l+1);}
    return storage_scope(path);
}
static const char *storage_call_scope(u64 *x) {
    switch(x[8]) {
    case 34:case 35:case 48:case 53:case 54:case 56:case 79:case 88:case 291:case 439: return storage_fd_scope((i64)x[0],(const char*)x[1]);
    case 52:case 55:case 80:return storage_fd_scope((i64)x[0]);
    case 43:case 45:case 49:return storage_scope((const char*)x[0]);
    default:return nullptr;
    }
}
static bool fscrypt_ioctl(u64 *x) {
    if(x[8]!=29)return false;
    u32 cmd=(u32)x[1]; return ((cmd>>8)&255)==0x66&&(cmd&255)>=19&&(cmd&255)<=27;
}
#endif

#ifdef WINMONY_ACCOUNT_OWNER
// Droidmony's directory ownership model (user.droidmony.owner), restricted to
// observed original account/storage categories. No permission or key-policy changes.
static i64 account_directory_owner(u64 *x,i64 rc) {
    const u64 nr=x[8];const bool by_fd=nr==55||nr==80;const bool write=nr==54||nr==55;
    if(rc||(!write&&nr!=79&&nr!=80))return rc;
    St *st=write?nullptr:(St*)x[by_fd?1:2];
    if(st&&(st->mode&0170000)!=0040000)return rc;
    const char *path_arg=by_fd?nullptr:(const char*)x[1];
    if(!storage_fd_scope((i64)x[0],path_arg))return rc;
    i64 fd=(i64)x[0];bool opened=false;
    if(!by_fd) {
        if(!path_arg||!*path_arg)return rc;
        Path path;if(tr(path_arg,path))return rc;
        fd=sc(N_openat,x[0],(u64)path.p,0x80000|0x8000|0x4000);
        if(fd<0)return rc; opened=true;
    }
    alignas(8) u8 buf[128];St *actual=(St*)buf;
    if(!sc(N_fstat,fd,(u64)buf)&&(actual->mode&0170000)==0040000&&actual->uid==real_uid()
       && (!st||(actual->ino==st->ino&&actual->dev==st->dev))) {
        static const char key[]="user.droidmony.owner";
        u32 pair[2]={0,0};i64 n=sc(10,fd,(u64)key,(u64)pair,8);
        if(write&&(n==-61||n==8)) {
            u32 u=x[by_fd?1:2],g=x[by_fd?2:3];
            if(u!=~0u)pair[0]=u;if(g!=~0u)pair[1]=g;
            rc=sc(7,fd,(u64)key,(u64)pair,8,0);
            say("WMOWNER pid=%d nr=%d rc=%d\n",(u64)mypid(),nr,rc);
        } else if(write)rc=n<0?n:-5;
        else if(n==8){st->uid=pair[0];st->gid=pair[1];}
    }
    if(opened)sc(N_close,fd);
    return rc;
}
#endif

#ifdef WINMONY_PROFILE_OWNER
// Account DB directory metadata only. These labels contain no dynamic path,
// file name, account identifier, value, or credential. Observe, never repair.
static bool account_under(const char *p,const char *prefix) {
    if(!p)return false; int n=strlen(prefix); return pre(p,prefix)&&(!p[n]||p[n]=='/');
}
static const char *account_db_scope(const char *p) {
    if(account_under(p,"/data/service/el1/public/database/os_account_mgr_service/kvdb"))return "account-db-kvdb";
    if(account_under(p,"/data/service/el1/public/database/os_account_mgr_service"))return "account-db";
    if(account_under(p,"/data/service/el1/public/account"))return "account-dir";
    if(account_under(p,"/data/service/el1/public/for-all-app/account"))return "account-shared-dir";
    // The original AccountMgr also constructs service/el2/<local-id>/account/app_account/database/.
    // Never log the local identifier; accept only decimal path components.
    static const char user_prefix[]="/data/service/el2/";
    if(p&&pre(p,user_prefix)) {
        const char *tail=p+sizeof(user_prefix)-1;int digits=0;
        while(*tail>='0'&&*tail<='9'&&digits<10){++tail;++digits;}
        if(digits&&*tail=='/') {
            if(account_under(tail,"/account/app_account/database/kvdb"))return "user-app-account-kvdb";
            if(account_under(tail,"/account/app_account/database"))return "user-app-account-db";
            if(account_under(tail,"/account/app_account"))return "user-app-account";
            if(account_under(tail,"/account"))return "user-account-dir";
        }
    }
    return nullptr;
}
// Fixed path classes only; never expose installed names, data contents, IDs,
// or credential paths from the actual original bundle manager.
#ifdef WINMONY_INSTALLS_CWD
// The original installer opens a system library relative to the guest root.
// Check both lookups through the normal runtime before selecting a cwd.
// Do not change the loader, its namespaces, file metadata or syscall results.
static constexpr char installs_lib[]="/system/lib64/libcode_crypto_metadata_process_utils.z.so";
static i64 installs_access(const char *name) {
    u64 args[9]={(u64)-100,(u64)name,4,0,0,0,0,0,439};
    return go(args);
}
extern "C" void winmony_installs_cwd() {
    if(ids.e!=3060 || (ns && ns->rl))return;
    i64 relative=installs_access(installs_lib+1);
    i64 absolute=installs_access(installs_lib);
    say("WMINSTALLS pid=%d relative=%d absolute=%d\n",(u64)mypid(),relative,absolute);
    if(relative!=-ENOENT || absolute!=0)return;
    u64 args[9]={(u64)"/",0,0,0,0,0,0,0,49};
    i64 result=go(args);
    say("WMINSTALLS pid=%d chdir=%d recheck=%d\n",(u64)mypid(),result,installs_access(installs_lib+1));
}
#endif

static const char *bms_install_scope(const char *p) {
    if(!p)return nullptr;
    if(eq(p,"/system/lib64/libcode_crypto_metadata_process_utils.z.so"))return "codecrypto-lib";
    if(account_under(p,"/system/app/SceneBoard"))return "scene-source";
    if(account_under(p,"/system/app/SettingsData"))return "settings-source";
    if(account_under(p,"/data/service/el1/public/bms/bundle_manager_service/app_copy_temp"))return "bms-copy-temp";
    if(account_under(p,"/data/service/el1/public/bms/bundle_manager_service/app_temp"))return "bms-app-temp";
    if(account_under(p,"/data/app/el1/bundle/public/com.ohos.sceneboard"))return "scene-bundle";
    if(account_under(p,"/data/app/el1/bundle/public/com.ohos.settingsdata"))return "settings-bundle";
    if(account_under(p,"/data/app/el1/bundle"))return "app-bundle";
    if(account_under(p,"/data/storage/el1/bundle"))return "storage-bundle";
    if(account_under(p,"/data/app/el2"))return "app-user-storage";
    if(account_under(p,"/data/service/el1/public/profiles"))return "profile-store";
    return nullptr;
}
using ScopeFn=const char *(*)(const char *);
static const char *scoped_at(i64 fd,const char *p,ScopeFn scope) {
    if(!p||!*p)return nullptr;
    if(*p=='/')return scope(p);
    char path[512];i64 n;
    if(fd==-100) {n=sc(17,(u64)path,500);if(n<=1)return nullptr;--n;}
    else if(fd>=0){char link[48]="/proc/self/fd/";*num(link+14,(u64)fd)=0;n=sc(N_readlinkat,-100,(u64)link,(u64)path,500);}
    else return nullptr;
    if(n<=0||n>500)return nullptr;path[n]=0;
    n=back(path,n);if(n<=0||n>500)return nullptr;path[n]=0;
    int l=strlen(p);if(n+l+2>=512)return nullptr;
    if(path[n-1]!='/')path[n++]='/';memcpy(path+n,p,l+1);
    return scope(path);
}
static void observe_account_db(u64 *x,i64 result) {
    const u64 nr=x[8];
    // All directory creation/ownership calls and failed path lookups only.
    if(nr!=34&&nr!=53&&nr!=54&&!(result<0&&(nr==48||nr==56||nr==79||nr==291||nr==439)))return;
    if(const char *scope=scoped_at((i64)(i32)x[0],(const char*)x[1],account_db_scope))
        say("WMACCOUNTDB pid=%d uid=%d gid=%d scope=%s nr=%d rc=%d\n",(u64)mypid(),(u64)ids.e,(u64)ids.ge,scope,nr,result);
}
static void observe_install_paths(u64 *x,i64 result) {
    const u64 nr=x[8];
    if(nr!=34&&nr!=48&&nr!=53&&nr!=54&&nr!=56&&nr!=78&&nr!=79&&nr!=291&&nr!=439)return;
    if(result>=0&&nr!=56)return;
    const char *arg=(const char*)x[1];
    if(result>=0&&arg&&*arg!='/'&&!account_under(arg,"system/app/SceneBoard")&&!account_under(arg,"system/app/SettingsData")&&!eq(arg,"system/lib64/libcode_crypto_metadata_process_utils.z.so")&&!eq(arg,"SceneBoard.hap")&&!eq(arg,"SettingsData.hap")&&!eq(arg,"libcode_crypto_metadata_process_utils.z.so"))return;
#ifdef WINMONY_INSTALLS_CWD
    if(ids.e==3060 && arg && eq(arg,installs_lib+1)) {
        char cwd[512];
        i64 len=sc(17,(u64)cwd,sizeof(cwd));
        say("WMINSTALLS pid=%d tid=%d nr=%d rc=%d at_root=%d\n",
            (u64)mypid(),sc(N_gettid),nr,result,(u64)(len>0 && eq(cwd,root)));
    }
#endif
    const char *scope=scoped_at((i64)(i32)x[0],arg,bms_install_scope);
    if(!scope)return;
    // Observe failures and actual source/metadata-library opens, not all app file IO.
    if(result>=0&&!(nr==56&&(eq(scope,"scene-source")||eq(scope,"settings-source")||eq(scope,"codecrypto-lib"))))return;
    say("WMBMSPATH pid=%d uid=%d gid=%d scope=%s nr=%d rc=%d\n",(u64)mypid(),(u64)ids.e,(u64)ids.ge,scope,nr,result);
}
#endif

extern "C" i64 rt_sys(u64 *x) {
    const u64 nr = x[8];
    // Record signal requests before dispatch, including self-directed termination.
    const bool thread_group = nr == 131;
    if ((nr == 129 || nr == 130 || thread_group || nr == 138) &&
        (x[thread_group ? 2 : 1] == 9 || x[thread_group ? 2 : 1] == 15)) {
        say("WMSIG sender=%d tid=%d uid=%d nr=%d target=%d signal=%d\n",
            (u64)mypid(), sc(N_gettid), (u64)ids.e, nr,
            (u64)(i64)(i32)x[0], x[thread_group ? 2 : 1]);
    }
    const char *scope = nullptr;
    switch (nr) {
    case 34: case 35: case 48: case 53: case 54: case 56: case 79: case 291: case 439: {
        const char *p = (const char *)x[1];
        if (p && *p == '/') {
            if (profile_path(p)) scope = "profiles";
            else if (pre(p, "/data/service/el1/public/bms/")) scope = "bms";
        }
        break;
    }
    case 52:
        if (fd_is_profile(x[0])) scope = "profiles-fd";
        break;
    }
    const u64 arg = nr == 79 ? 0 : nr == 52 ? x[1] : x[2];
#ifdef WINMONY_STORAGE_TRACE
    const char *storage=storage_call_scope(x);
    bool crypt=fscrypt_ioctl(x);u32 request=(u32)x[1];
#endif
    i64 result = upstream_rt_sys(x);
#ifdef WINMONY_PROFILE_OWNER
    result = profile_owner(x, result);
    observe_account_db(x,result);
    observe_install_paths(x,result);
#endif
#ifdef WINMONY_ACCOUNT_OWNER
    result = account_directory_owner(x,result);
#endif
    if (scope) {
        // Only scope and numeric metadata. Do not record bundle names or file contents.
        say("WMFS pid=%d tid=%d uid=%d gid=%d scope=%s nr=%d arg2=%x rc=%d\n",
            (u64)mypid(), sc(N_gettid), (u64)ids.e, (u64)ids.ge, scope, nr, arg, result);
    }
#ifdef WINMONY_STORAGE_TRACE
    if(storage) say("WMSTORAGE pid=%d uid=%d scope=%s nr=%d rc=%d\n",(u64)mypid(),(u64)ids.e,storage,nr,result);
    if(crypt) say("WMFSCRYPT pid=%d uid=%d request=%x rc=%d\n",(u64)mypid(),(u64)ids.e,(u64)request,result);
#endif
    return result;
}
