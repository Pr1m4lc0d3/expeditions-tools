; flot_tramp.asm -- mud footprint hook (plugin step 3). Site 0x140D09720 in sub_140D091E0 (mud/water per wheel):
;   140D09720  f30f594c2470  mulss xmm1, [rsp+70h]     ; * 2*max(w,0.2)*r
;   140D09726  f30f594e34    mulss xmm1, [rsi+34h]     ; * PushResistance        -> xmm1 = support before the 128 cap
; replaced by jmp near-stub -> here (the only branch into the span targets its first byte, checked 12-17).
; Replays both, then flot_adjust(wheel=rdi, substance=rsi, rbp, &blk{game rsp, type r14d, support}) -> xmm1,
; back to 0x140D0972B (comiss with the max recorder, then the 128 cap). rdi/rsi/rbp/r14 are not touched.
EXTERN flot_adjust:PROC
PUBLIC flot_tramp
PUBLIC g_flot_return
.data
g_flot_return QWORD 0
.code
flot_tramp PROC
    mulss xmm1, dword ptr [rsp+70h]
    mulss xmm1, dword ptr [rsi+34h]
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
    sub rsp, 144                ; 32 shadow + 16 block + 6 x 16 xmm
    lea rax, [rbx+72]           ; the game's rsp (9 pushes)
    mov [rsp+32], rax
    mov dword ptr [rsp+40], r14d
    movss dword ptr [rsp+44], xmm1
    movdqu [rsp+48], xmm0
    movdqu [rsp+64], xmm2
    movdqu [rsp+80], xmm3
    movdqu [rsp+96], xmm4
    movdqu [rsp+112], xmm5
    mov rcx, rdi
    mov rdx, rsi
    mov r8, rbp
    lea r9, [rsp+32]
    call flot_adjust
    movaps xmm1, xmm0
    movdqu xmm0, [rsp+48]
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
    jmp qword ptr [g_flot_return]
flot_tramp ENDP
END
