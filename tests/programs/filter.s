; A digital filter on a sawtooth: five coefficients on numbers with a sign.
PAST = 0x2000                   ; the last five samples, newest first
OUT = 0x7FA0

start:  ldi w3, #0x7E00
        ldsp w3
        ldi w0, #PAST
        ldi r7, #10
        clr r2
wipe:   st [w0]+, r2
        djnz r7, wipe
        ldi w0, #0
        push w0                 ; the sawtooth
sample: pop w0
        add w0, #0x0333
        cmp w0, #0x2000
        blt fits
        sub w0, #0x4000
fits:   push w0
        ldi w0, #PAST+8         ; everything one place on
        ldi w1, #PAST+10
        ldi r7, #4
move:   mov w2, -[w0]
        st -[w1], w2
        djnz r7, move
        pop w2
        push w2
        st [PAST], w2
        ldi w2, #0              ; sum
        ldi r7, #0
taps:   push w3
        mov r1, r7
        clr r0
        shl w0, #1
        add w0, #PAST
        mov w1, [w0]            ; sample
        mov r1, r7
        clr r0
        add w0, #coefficients
        mov r6, [w0]            ; coefficient, unsigned
        clr r0
        tst w1
        bpl positive
        neg w1
        com r0
positive: mov r1, r2            ; high byte times coefficient, low byte left out but for its top bit
        push w0
        mov w0, w1
        shr w0, #6
        mul w0, r6
        shr w0, #2
        mov w1, w0
        pop w0
        tst r0
        beq plus
        neg w1
plus:   add w2, w1
        pop w3
        inc r7, #1
        cmp r7, #5
        bne taps
        st [OUT], w2
        exts w2
        st [OUT+2], w2
        bra sample

coefficients: .byte 16, 64, 96, 64, 16

        .org 0xFFFE
        .word start
