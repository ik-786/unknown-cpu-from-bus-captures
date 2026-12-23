; A clock: the mains tick on the NMI line counts BCD digits, the main loop shows them on four digits.
TICKS = 0x2000
SEC = 0x2001
MIN = 0x2002
HOUR = 0x2003
DIGIT = 0x20
SEGMENT = 0x21

start:  ldi w3, #0x7E00
        ldsp w3
        ldi w0, #0x2359
        st [HOUR-1], w0         ; HOUR-1 = MIN: minutes in r0? the low byte goes to HOUR
        ldi r0, #0x59
        st [MIN], r0
        ldi r0, #0x23
        st [HOUR], r0
        ldi r0, #0x58
        st [SEC], r0
        clr.b [TICKS]
main:   ldi w1, #SEC
        ldi r5, #1              ; which digit is lit
        ldi r4, #2
two:    mov r0, [w1]+
        mov r1, r0
        and r0, #0x0F
        call show
        swap r1
        mov r0, r1
        and r0, #0x0F
        call show
        djnz r4, two
        bra main

show:   push w0                 ; digit r0 at place r5
        ldi w3, #glyphs
        add r7, r0
        adc r6, #0
        mov r0, [w3]
        st <SEGMENT, r0
        st <DIGIT, r5
        rol r5, #1
        pop w0
        ret

glyphs: .byte 0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F, 0, 0, 0, 0, 0, 0

tick:   push w0
        mov r0, [TICKS]
        inc r0, #1
        cmp r0, #2
        bcs keep
        clr r0
        st [TICKS], r0
        mov r0, [SEC]
        call bcd
        st [SEC], r0
        bne done
        mov r0, [MIN]
        call bcd
        st [MIN], r0
        bne done
        mov r0, [HOUR]
        add r0, #1
        daa r0
        cmp r0, #0x24
        bne hours
        clr r0
hours:  st [HOUR], r0
        bra done
keep:   st [TICKS], r0
done:   pop w0
        reti

bcd:    add r0, #1              ; next BCD number, 60 becomes 0
        daa r0
        cmp r0, #0x60
        bne same
        clr r0
same:   tst r0
        ret

        .org 0xFFFC
        .word tick, start
