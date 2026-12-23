; Shell sort of 40 bytes at DATA, a check that they are in order, and once more on their complement.
DATA = 0x2400
N = 40
SHOW = 0x10

start:  ldi w3, #0x7E00
        ldsp w3
again:  call sort
        call check
        st <SHOW, r1            ; 0 if all are in order
        ldi w2, #DATA           ; complement all bytes
        ldi r7, #N
flip:   com.b [w2]
        inc w2, #1
        djnz r7, flip
        inc.b [0x7F11]
        bra again

sort:   ldi r6, #N/2            ; gap
round:  mov r7, r6              ; i
next:   ldi w0, #DATA
        add r1, r7
        adc r0, #0
        mov r5, [w0]            ; value to insert
        mov r4, r7              ; j
shift:  cmp r4, r6
        bcs place
        push w0
        sub r1, r6
        sbc r0, #0
        mov r3, [w0]
        pop w0
        cmp r5, r3
        bcc place               ; in order already
        st [w0], r3
        sub r1, r6
        sbc r0, #0
        sub r4, r6
        bra shift
place:  st [w0], r5
        inc r7, #1
        cmp r7, #N
        bne next
        shr r6, #1
        bne round
        ret

check:  ldi w2, #DATA           ; r1 = number of neighbours out of order
        ldi r7, #N-1
        clr r1
look:   mov r0, [w2]+
        cmp r0, [w2]
        bls fine
        inc r1, #1
fine:   djnz r7, look
        ret

        .org 0xFFFE
        .word start
