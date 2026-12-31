/* Independent guest metadata-only proof for a newly created synthetic directory. */
.text
.global _start
_start:
    mov x0, #-100
    adr x1, target
    mov x2, #3058
    mov x3, #3058
    mov x4, #0
    mov x8, #54
    svc #0
    cbnz x0, failed
    mov x0, #-100
    adr x1, target
    adr x2, statbuf
    mov x3, #0
    mov x8, #79
    svc #0
    cbnz x0, failed
    adr x3, statbuf
    ldr w4,[x3,#24]
    cmp w4,#3058
    b.ne failed
    ldr w4,[x3,#28]
    cmp w4,#3058
    b.ne failed
    mov x0,#1
    adr x1,msg
    mov x2,#18
    mov x8,#64
    svc #0
    mov x0,#0
    b exit
failed:
    mov x0,#1
exit:
    mov x8,#93
    svc #0
target: .asciz "/data/service/el1/public/account"
msg: .ascii "WINMONY_LOADER_OK\n"
.bss
.align 4
statbuf: .skip 128
