; tramp.asm -- detour body for Expeditions.exe 0x140CF5CF9 (movaps xmm0,xmm10 / movss xmm9,[nanmask]).
; Live registers there: rsi = combineTruckAction, rdi = wheel model, rbp = frame, xmm10 = this wheel's drive torque.
; Calls  float skid_adjust(void* action, void* wheel, void* rbp, float torque)  and puts the result back in xmm10,
; then replays the two instructions the 13-byte patch covered and jumps back to 0x140CF5D06.
; Volatile GPRs, flags and xmm0-5 are preserved (xmm4 = 0.1 and xmm7 are live after the site).

EXTERN skid_adjust:PROC
PUBLIC skid_tramp
PUBLIC g_nanmask
PUBLIC g_return
PUBLIC g_site_rsp

.data
g_nanmask QWORD 0       ; absolute address of the game's float abs-mask constant (0x1422783A0 + slide)
g_return  QWORD 0       ; absolute address of 0x140CF5D06 + slide
g_site_rsp QWORD 0      ; the game's rsp at the site ([rsp+0x58] = this wheel's brake, [rsp+0x54] = wheel/chassis split)

.code
skid_tramp PROC
    mov g_site_rsp, rsp
    pushfq
    push rax
    push rcx
    push rdx
    push r8
    push r9
    push r10
    push r11
    push rbx
    mov rbx, rsp
    and rsp, -16
    sub rsp, 128                ; 32 shadow + 6 x 16 xmm save
    movdqu [rsp+32], xmm0
    movdqu [rsp+48], xmm1
    movdqu [rsp+64], xmm2
    movdqu [rsp+80], xmm3
    movdqu [rsp+96], xmm4
    movdqu [rsp+112], xmm5
    mov rcx, rsi
    mov rdx, rdi
    mov r8, rbp
    movaps xmm3, xmm10
    call skid_adjust
    movss xmm10, xmm0
    movdqu xmm0, [rsp+32]
    movdqu xmm1, [rsp+48]
    movdqu xmm2, [rsp+64]
    movdqu xmm3, [rsp+80]
    movdqu xmm4, [rsp+96]
    movdqu xmm5, [rsp+112]
    mov rsp, rbx
    pop rbx
    pop r11
    pop r10
    pop r9
    pop r8
    pop rdx
    pop rcx
    pop rax
    popfq
    ; --- replay the overwritten instructions ---
    movaps xmm0, xmm10
    push rax
    mov rax, g_nanmask
    movss xmm9, dword ptr [rax]
    pop rax
    jmp qword ptr [g_return]
skid_tramp ENDP
END
