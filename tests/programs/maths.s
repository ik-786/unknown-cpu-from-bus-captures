; 16 by 16 bit products, square roots and greatest common divisors of numbers from a generator.
SEED = 0x2000
OUT = 0x7F80

start:  ldi w3, #0x7E00
        ldsp w3
        ldi w0, #0xACE1
        st [SEED], w0
again:  call random
        mov w1, w0
        call random
        push w0
        push w1
        call product            ; w2:w3 = w0 * w1
        st [OUT], w2
        st [OUT+2], w3
        call root
        st [OUT+4], r7
        pop w1
        pop w0
        call common
        st [OUT+6], w0
        bra again

random: mov w0, [SEED]          ; 16-bit shift register
        shr w0, #1
        bcc no
        xor w0, #0xB400
no:     st [SEED], w0
        ret

product: mov w3, w1             ; add and shift: high word in w2, low word in w3
        ldi w2, #0
        ldi r2, #16
bits:   bbc r7, 0, skip
        add w2, w0
        bra move
skip:   tst r2                  ; clears carry
move:   rrc w2, #1
        rrc w3, #1
        djnz r2, bits
        ret

root:   ldi r7, #0              ; r7 = whole part of the square root of w2
        ldi r6, #0x80
guess:  or r7, r6
        mov r1, r7
        mul w0, r7
        cmp w0, w2
        bls low
        xor r7, r6
low:    shr r6, #1
        bne guess
        ret

common: cmp w0, w1              ; greatest common divisor of w0 and w1
        beq ready
        bcs less
        sub w0, w1
        bra common
less:   sub w1, w0
        bra common
ready:  ret

        .org 0xFFFE
        .word start
