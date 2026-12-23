; CRC-16 (polynomial 0x1021) of the program itself, block by block: bit by bit, and by a table for half a byte.
TABLE = 0x3000
SIZE = 20
RAM = 0x2C00 + (mark & 0x1F)    ; mark runs in the RAM, because it changes itself

start:  ldi w3, #0x7E00
        ldsp w3
        call make
        ldi w0, #mark
        ldi w1, #RAM
        ldi w2, #marked-mark
        copy
        ldi w1, #start
again:  ldi w0, #0xFFFF
        push w1
        ldi r7, #SIZE
byte:   mov r6, [w1]+
        xor r0, r6
        ldi r6, #8
bit:    shl w0, #1
        bcc zero
        xor w0, #0x1021
zero:   djnz r6, bit
        djnz r7, byte
        st [0x7F70], w0
        pop w1
        ldi w2, #0xFFFF
        ldi r7, #SIZE
quick:  mov r6, [w1]+
        xor r4, r6
        ldi r6, #2
half:   mov r1, r4              ; crc = crc << 4 ^ table[crc >> 12]
        shr r1, #4
        shl r1, #1
        clr r0
        add w0, #TABLE
        shl w2, #4
        xor w2, [w0]
        djnz r6, half
        djnz r7, quick
        cmp w2, [0x7F70]
        bne wrong
        inc.b [0x7F72]
        call RAM
wrong:  cmp w1, #here-10
        bcs again
        ldi w1, #start
        bra again

mark:   st [RAM+constant-mark], r5 ; into the next instruction, which has been read by now
        ldi r6, #0x55
constant = here - 1
        add r6, r4
        st <0x73, r6
        ret
marked:

make:   clr r7
        ldi w1, #TABLE
entry:  mov r0, r7
        swap r0
        clr r1
        ldi r6, #4
step:   shl w0, #1
        bcc even
        xor w0, #0x1021
even:   djnz r6, step
        st [w1]+, w0
        inc r7, #1
        cmp r7, #16
        bne entry
        ret

        .org 0xFFFE
        .word start
