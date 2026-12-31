/* Original minimal Linux AArch64 loader smoke test; no proprietary code. */
.text
.global _start
_start:
    mov x0, #1
    adr x1, msg
    mov x2, #18
    mov x8, #64
    svc #0
    mov x0, #0
    mov x8, #93
    svc #0
msg:
    .ascii "WINMONY_LOADER_OK\n"
