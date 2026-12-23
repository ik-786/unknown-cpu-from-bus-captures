; Conway's game of life on 16 by 16 cells with wrapped edges, one byte per cell.
OLD = 0x3000
NEW = 0x3100

start:  ldi w3, #0x7E00
        ldsp w3
        ldi w1, #OLD
        clr r0
        clr r4
empty:  st [w1]+, r4
        dec r0, #1
        bne empty
        ldi w2, #pattern
        ldi r0, #pattern_end-pattern
place:  mov r3, [w2]+           ; low half of the address in w1
        ldi r2, #hi(OLD)
        ldi r1, #1
        st [w1], r1
        djnz r0, place

turn:   clr r7                  ; cell number: high half row, low half column
cell:   clr r6                  ; living neighbours
        ldi w0, #around
        ldi r4, #8
count:  mov r5, [w0]+           ; offset in columns
        add r5, r7
        and r5, #0x0F
        mov r3, [w0]+           ; offset in rows
        add r3, r7
        and r3, #0xF0
        or r3, r5
        ldi r2, #hi(OLD)
        add r6, [w1]
        djnz r4, count
        ldi r2, #hi(OLD)
        mov r3, r7
        mov r5, [w1]
        cmp r6, #3
        beq live
        cmp r6, #2
        beq keep
        clr r5
        bra keep
live:   ldi r5, #1
keep:   ldi r2, #hi(NEW)
        st [w1], r5
        inc r7, #1
        bne cell
        ldi w0, #NEW
        ldi w1, #OLD
        ldi w2, #256
        copy
        inc.b [0x7F60]
        bra turn

around: .byte -1, -16, 0, -16, 1, -16, -1, 0, 1, 0, -1, 16, 0, 16, 1, 16
pattern: .byte 0x01, 0x12, 0x20, 0x21, 0x22, 0x88, 0x89, 0x8A, 0x9B, 0xAB
pattern_end:
        .org 0xFFFE
        .word start
