; demo.a51 -- one check per feature of the extension unit; each prints its letter, a failure prints '?'.  Expected: "SD1RCWBT ok"
DPL1 = 0x84
DPH1 = 0x85
DPS  = 0x86
CBL  = 0xA1
XIE  = 0xA8
XMODE = 0xA9
DSEGL = 0xB1
DSEG1L = 0xB3
SSEGL = 0xB5
XA0 = 0xE1
XA1 = 0xE2
XA2 = 0xE3
XA3 = 0xE4
XCMD = 0xE7
XD0 = 0xF1
XD1 = 0xF2
XD2 = 0xF3
XD3 = 0xF4
TICK = 0x20                             ; bit 0 of byte 24h: the interrupt came

        .area VEC (ABS,CODE)
        .org 0x0000
        ljmp start
        .org 0x000B                     ; line 1
        setb TICK
        mov XD0,#0                      ; clear the source: write 0 to 1000_0008h
        mov XA0,#0x08
        mov XCMD,#0x06
        reti
        .org 0x0040
start:  mov sp,#0x7F
        clr TICK
        mov XA3,#0x10                   ; XA = 1000_0000h, the test bench's character port
        mov XA2,#0
        mov XA1,#0
        mov XA0,#0
        mov XMODE,#0x81                 ; let interrupts through, lock the mode
; S: segments overlap: 0010h:1234h and 0011h:0234h are one byte (linear 11234h)
        mov DSEGL,#0x10
        mov dptr,#0x1234
        mov a,#0x5A
        movx @dptr,a
        mov DSEGL,#0x11
        mov dptr,#0x0234
        clr a
        movx a,@dptr
        mov r7,#'S
        lcall check
; D: on-chip data RAM (linear below 4000h)
        mov DSEGL,#0
        mov dptr,#0x0100
        mov a,#0x5A
        movx @dptr,a
        clr a
        movx a,@dptr
        mov r7,#'D
        lcall check
; 1: the second data pointer has a segment of its own
        mov DSEG1L,#0x10
        mov DPL1,#0x34
        mov DPH1,#0x12
        mov DPS,#1
        clr a
        movx a,@dptr
        mov DPS,#0
        mov r7,#'1
        lcall check
; R: MOVX @Ri through the stack segment
        mov SSEGL,#0x10
        mov p2,#0x12
        mov r0,#0x34
        clr a
        movx a,@r0
        mov r7,#'R
        lcall check
; C: the data channel reads the same byte at its 32-bit address, 8001_1234h
        mov XA3,#0x80
        mov XA2,#0x01
        mov XA1,#0x12
        mov XA0,#0x34
        mov XCMD,#0x00                  ; byte load
        mov a,XD0
        mov r7,#'C
        lcall check
; W: a 32-bit store, then one of its bytes through MOVX (segment 0010h, offset 1242h = linear 11242h)
        mov XD0,#0x11
        mov XD1,#0x22
        mov XD2,#0x5A
        mov XD3,#0x44
        mov XA3,#0x80                   ; (printing a letter has moved XA)
        mov XA2,#0x01
        mov XA1,#0x12
        mov XA0,#0x40
        mov XCMD,#0x06                  ; word store
        mov DSEGL,#0x10
        mov dptr,#0x1242
        clr a
        movx a,@dptr
        mov r7,#'W
        lcall check
; B: a subroutine in code bank 1
        mov CBL,#1
        clr a
        lcall 0x8000
        mov r7,#'B
        lcall check
; T: the interrupt on line 1
        mov XA3,#0x10
        mov XA2,#0
        mov XA1,#0
        mov XIE,#0x82
        mov r6,#0
1$:     jb TICK,2$
        djnz r6,1$
2$:     clr a
        jnb TICK,3$
        mov a,#0x5A
3$:     mov XIE,#0
        mov r7,#'T
        lcall check
        mov r7,#0x20
        lcall putc
        mov r7,#'o
        lcall putc
        mov r7,#'k
        lcall putc
        mov r7,#0x0A
        lcall putc
        mov XA0,#0x04                   ; done
        mov XCMD,#0x06
        sjmp .
check:  cjne a,#0x5A,1$
        sjmp putc
1$:     mov r7,#'?
putc:   mov XA3,#0x10
        mov XA2,#0
        mov XA1,#0
        mov XA0,#0
        mov XD0,r7
        mov XCMD,#0x06
        ret
        .area BANK1 (ABS,CODE)
        .org 0x8000
        mov a,#0x5A
        ret
