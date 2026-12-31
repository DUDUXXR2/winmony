/* Disposable synthetic account DB directory; actual syscall results only. */
.text
.global _start
_start:
    mov x0,#-100
    adr x1,missing
    mov x2,#448
    mov x8,#34
    svc #0
    cmn x0,#2
    b.ne failed
    mov x0,#-100
    adr x1,user_missing
    mov x2,#448
    mov x8,#34
    svc #0
    cmn x0,#2
    b.ne failed
    mov x0,#-100
    adr x1,parent
    mov x2,#0
    mov x3,#0
    mov x8,#56
    svc #0
    cmp x0,#0
    b.lt failed
    mov x19,x0
    adr x1,child
    mov x2,#448
    mov x8,#34
    svc #0
    cbnz x0,failed
    mov x0,x19
    mov x8,#57
    svc #0
    mov x0,#1
    adr x1,ok
    mov x2,#18
    mov x8,#64
    svc #0
    mov x0,#0
    b done
failed:
    mov x0,#1
done:
    mov x8,#93
    svc #0
missing: .asciz "/data/service/el1/public/database/os_account_mgr_service/kvdb/missing-parent/child"
user_missing: .asciz "/data/service/el2/100/account/app_account/database/kvdb"
parent: .asciz "/data/service/el1/public/database/os_account_mgr_service"
child: .asciz "kvdb"
ok: .ascii "WINMONY_LOADER_OK\n"
