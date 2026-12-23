; Traffic lights at a crossing: a table of states, a tick on INT2, a push button on INT1, traps as system calls.
TICKS = 0x2000
ASKED = 0x2001                  ; bit 0: somebody pushed the button
LIGHTS = 0xB0

start:  ldi w3, #0x7E00
        ldsp w3
        clr r0
        st [TICKS], r0
        st [ASKED], r0
        ei
        ldi w2, #states
state:  mov r0, [w2]+           ; lights
        trap #1
        mov r0, [w2]+           ; how long
        trap #0
        mov r0, [w2]+           ; what then
        bbs r0, 7, first
        bbc r0, 0, state        ; go on
        mov r1, [ASKED]
        bbc r1, 0, state
        bclr r1, 0
        st [ASKED], r1
        ldi r0, #0x81           ; green for those on foot
        trap #1
        ldi r0, #2
        trap #0
        bra state
first:  ldi w2, #states
        inc.b [0x7FB2]
        bra state

states: .byte 0b00001100, 3, 0
        .byte 0b00001010, 1, 0
        .byte 0b00001001, 1, 1
        .byte 0b00011001, 1, 0
        .byte 0b00100001, 2, 0
        .byte 0b00010001, 1, 0
        .byte 0b00001001, 1, 0x80

delay:  push w1                 ; trap 0: r0 ticks
        ei
        mov r2, [TICKS]
        add r2, r0
sleep:  mov r3, [TICKS]
        sub r3, r2
        bpl awake
        wait
        bra sleep
awake:  pop w1
        reti

lamps:  push w0                 ; trap 1: shows r0, one lamp after the other
        push w1
        clr r1
        ldi r2, #8
lamp:   rrc r0, #1
        rlc r1, #1
        st <LIGHTS, r1
        djnz r2, lamp
        com r1
        st <LIGHTS+1, r1
        pop w1
        pop w0
        reti

tick:   inc.b [TICKS]
        reti

button: push w0
        mov r0, [ASKED]
        bset r0, 0
        st [ASKED], r0
        pop w0
        reti

        .org 0xFF80
        .word delay, lamps
        .org 0xFFFA
        .word button, tick, start
