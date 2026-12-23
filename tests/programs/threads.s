; An interpreter for threaded code: a program is a list of addresses, w2 walks along it, a stack of words hangs
; on w3. The program counts the prime numbers below 14.
FLAGS = 0x2800
TOP = 0x2F00
LIMIT = 14

start:  ldi w3, #0x7E00
        ldsp w3
again:  ldi w3, #TOP
        ldi w2, #program
next:   mov w0, [w2]+
        jmp [w0]

lit:    mov w0, [w2]+           ; push the word that follows
        st -[w3], w0
        bra next
dup:    mov w0, [w3]
        st -[w3], w0
        bra next
drop:   inc w3, #2
        bra next
swap2:  mov w0, [w3]
        xch w0, [w3+2]
        st [w3], w0
        bra next
over:   mov w0, [w3+2]
        st -[w3], w0
        bra next
plus:   mov w0, [w3]+
        addm [w3], w0
        bra next
less:   mov w0, [w3]+           ; -1 if second < top
        ldi w1, #0
        cmp w0, [w3]
        bls notless
        com w1
notless: st [w3], w1
        bra next
fetch:  mov w0, [w3]
        mov r1, [w0]
        clr r0
        st [w3], w0
        bra next
store:  mov w0, [w3]+
        mov w1, [w3]+
        st [w0], r3
        bra next
jump:   mov w2, [w2]
        bra next
jz:     mov w0, [w3]+
        beq jump
        inc w2, #2
        bra next
show:   mov w0, [w3]+
        st [0x7F90], w0
        bra next
stop:   inc.w [0x7F92]
        bra again

program: .word lit, 0
clear:  .word lit, 1, over, lit, FLAGS, plus, store
        .word lit, 1, plus, dup, lit, LIMIT, less, jz, sieve, jump, clear
sieve:  .word drop, lit, 2
number: .word dup, dup, plus
cross:  .word dup, lit, LIMIT, less, jz, crossed
        .word dup, lit, FLAGS, plus, lit, 0, swap2, store, over, plus, jump, cross
crossed: .word drop, lit, 1, plus, dup, lit, 4, less, jz, tally, jump, number
tally:  .word drop, lit, 0, lit, 2
count:  .word dup, lit, FLAGS, plus, fetch, jz, none
        .word swap2, lit, 1, plus, swap2
none:   .word lit, 1, plus, dup, lit, LIMIT, less, jz, over2, jump, count
over2:  .word drop, show, stop

        .org 0xFFFE
        .word start
