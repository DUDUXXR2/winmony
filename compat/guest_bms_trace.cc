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
    i64 result = upstream_rt_sys(x);
#ifdef WINMONY_PROFILE_OWNER
    result = profile_owner(x, result);
#endif
    if (scope) {
        // Only scope and numeric metadata. Do not record bundle names or file contents.
        say("WMFS pid=%d tid=%d uid=%d gid=%d scope=%s nr=%d arg2=%x rc=%d\n",
            (u64)mypid(), sc(N_gettid), (u64)ids.e, (u64)ids.ge, scope, nr, arg, result);
    }
    return result;
}
