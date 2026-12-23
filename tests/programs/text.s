; Counts, writes the numbers in decimal into a line of text and sends the line to the printer port.
LINE = 0x2100
COUNT = 0x2200
PRINTER = 0x30

start:  ldi w3, #0x7E00
        ldsp w3
        ldi w0, #9990
        st [COUNT], w0
again:  ldi w0, #words          ; "Batch      kg"
        ldi w1, #LINE
        ldi w2, #length
        copy
        mov w0, [COUNT]
        add w0, #7
        st [COUNT], w0
        ldi w1, #LINE+11
        call number
        ldi w1, #LINE
        call print
        bra again

number: ldi r4, #10             ; w0 in decimal, last digit at -[w1]
digit:  push w1
        mov r3, r1              ; 16 by 8 bits: high byte first, the rest goes on with the low byte
        clr r2
        xch r1, r0
        clr r0
        div w0, r4
        mov r5, r1              ; high byte of the quotient
        mov r1, r3
        div w0, r4
        mov r3, r0              ; the digit
        mov r0, r5
        mov r5, r3
        pop w1
        add r5, #0x30
        st -[w1], r5
        tst w0
        bne digit
        ret

print:  clr r7                  ; until the zero, with a checksum in r7
more:   mov r0, [w1]+
        beq end
        add r7, r0
        st <PRINTER, r0
        bra more
end:    st <PRINTER+1, r7
        ret

words:  .ascii "Batch            kg\r\n"
        .byte 0
length = here - words

        .org 0xFFFE
        .word start
