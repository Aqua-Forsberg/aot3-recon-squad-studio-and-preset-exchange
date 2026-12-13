/* AOT3 keeps its shader temporaries live across its leaf look getters.
   Save all volatile registers except the return value. Windows x64. */
.text
.macro getter label, target
.p2align 4
.globl \label
.seh_proc \label
\label:
    subq $184, %rsp
    .seh_stackalloc 184
    .seh_endprologue
    movq %rcx,32(%rsp)
    movq %rdx,40(%rsp)
    movq %r8,48(%rsp)
    movq %r9,56(%rsp)
    movq %r10,64(%rsp)
    movq %r11,72(%rsp)
    movaps %xmm0,80(%rsp)
    movaps %xmm1,96(%rsp)
    movaps %xmm2,112(%rsp)
    movaps %xmm3,128(%rsp)
    movaps %xmm4,144(%rsp)
    movaps %xmm5,160(%rsp)
    call \target
    movaps 80(%rsp),%xmm0
    movaps 96(%rsp),%xmm1
    movaps 112(%rsp),%xmm2
    movaps 128(%rsp),%xmm3
    movaps 144(%rsp),%xmm4
    movaps 160(%rsp),%xmm5
    movq 32(%rsp),%rcx
    movq 40(%rsp),%rdx
    movq 48(%rsp),%r8
    movq 56(%rsp),%r9
    movq 64(%rsp),%r10
    movq 72(%rsp),%r11
    addq $184,%rsp
    ret
.seh_endproc
.endm
getter look_gate, anzu_look
getter body_gate, anzu_body

