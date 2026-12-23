; A receiver: every interrupt puts a byte into a ring buffer, the main loop takes bytes out and turns them round.
RING = 0x2000                   ; 32 bytes
HEAD = 0x2040                   ; where the next byte goes in
TAIL = 0x2041                   ; where the next byte comes out
STATE = 0x2042                  ; of the generator that stands for the line
PORT = 0x01

start:  ldi w3, #0x7E00
        ldsp w3
        ldi w0, #0
        st [HEAD], w0
        ldi r0, #0x3D
        st [STATE], r0
        ei
main:   mov r6, [TAIL]
idle:   di
        cmp r6, [HEAD]
        bne some
        ei
        wait
        bra idle
some:   ei
        ldi w1, #RING
        add r3, r6
        mov r4, [w1]
        inc r6, #1
        and r6, #0x1F
        st [TAIL], r6
        ldi r7, #8              ; the bits in the other order
turn:   shr r4, #1
        rlc r5, #1
        djnz r7, turn
        st <PORT, r5
        cmp r5, #0x80
        bcs main
        call long
        bra main

long:   ldi r7, #25             ; work that takes longer than the next byte
spin:   mul w0, r5
        add r1, r7
        djnz r7, spin
        st <PORT+1, r1
        ret

receive: push w0
        push w1
        mov r0, [STATE]
        shr r0, #1
        bcc plain
        xor r0, #0xB8
plain:  st [STATE], r0
        ldi w1, #RING
        mov r1, [HEAD]
        add r3, r1
        st [w1], r0
        inc r1, #1
        and r1, #0x1F
        st [HEAD], r1
        pop w1
        pop w0
        reti

        .org 0xFFFA
        .word receive, start, start
