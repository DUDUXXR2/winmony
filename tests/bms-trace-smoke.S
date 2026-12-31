/* Synthetic, read-only openat failure for the diagnostic runtime. */
.text
.global _start
_start:
    mov x0, #-100
    adr x1, missing
    mov x2, #0
    mov x3, #0
    mov x8, #56
    svc #0
    cmn x0, #2
    b.ne failed
    mov x0, #1
    adr x1, ok
    mov x2, #18
    mov x8, #64
    svc #0
    mov x0, #0
    b done
failed:
    mov x0, #1
done:
    mov x8, #93
    svc #0
missing:
    .asciz "/data/service/el1/public/bms/winmony-nonexistent"
ok:
    .ascii "WINMONY_LOADER_OK\n"
