; Places five queens on a board of 5 by 5 so that none attacks another, and shows every solution as column numbers.
N = 5
ROWS = 0x2000                   ; column of the queen in each row
SHOW = 0x50

start:  ldi w3, #0x7E00
        ldsp w3
        clr r7                  ; row
        clr r5                  ; column to try
square: cmp r5, #N
        beq back
        call safe
        bcs next
        call where
        st [w0], r5
        inc r7, #1
        clr r5
        cmp r7, #N
        bne square
        call found
back:   tst r7
        beq start
        dec r7, #1
        call where
        mov r5, [w0]
next:   inc r5, #1
        bra square

where:  ldi w0, #ROWS           ; w0 = address of row r7
        add r1, r7
        ret

safe:   mov r6, r7              ; carry set if a queen above attacks column r5 of row r7
        beq yes
        call where
above:  mov r4, -[w0]
        sub r4, r5
        beq no
        bcc right
        neg r4
right:  mov r3, r7              ; distance in rows
        sub r3, r6
        inc r3, #1
        cmp r3, r4
        beq no
        djnz r6, above
yes:    sub r4, r4              ; clears carry
        ret
no:     com r4                  ; sets carry
        ret

found:  ldi w0, #ROWS
        ldi w1, #0x7F00+SHOW
        ldi w2, #N
        copy
        inc.w [ROWS+16]
        ret

        .org 0xFFFE
        .word start
