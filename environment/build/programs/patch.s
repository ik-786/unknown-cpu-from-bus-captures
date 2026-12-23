; Copies a loop into the RAM, changes instructions in it and runs it there: the bytes already in the queue are old.
RAM = 0x2800 + (first & 0x1F)  ; the first bytes of the instructions are only right at such an address
OUT = 0x40

start:  ldi w3, #0x7E00
        ldsp w3
        ldi r7, #3
again:  ldi w0, #first
        ldi w1, #RAM
        ldi w2, #last-first
        copy
        ldi w0, #RAM+value-first
        call RAM
        inc.b [w0]
        ldi w1, #RAM
        call [w1]
        ldi w0, #RAM+after-first+1
        ldi r2, #0x5A
        call RAM
        inc r7, #1
        st <OUT+2, r7
        bra again

first:  ldi r5, #4
turn:   ldi r2, #0x11
value = here - 1
        st [w0], r2             ; into an instruction that has been read already, or not yet
after:  ldi r3, #0x22
        xor r2, r3
        st <OUT, r2
        add r2, r5
        st <OUT+1, r2
        djnz r5, turn
        ret
last:
        .org 0xFFFE
        .word start
