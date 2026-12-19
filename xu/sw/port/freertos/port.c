/* port.c -- FreeRTOS port for the T51 in t51 mode (sdcc -mt51), portable/SDCC/T51.
 *
 * Shape of the old Cygnal 8051 SDCC port (save registers on the IRAM stack, copy the IRAM stack out of the
 * core on every switch, RETI on every restore), adapted to the -mt51 machine of toolchain/doc/abi-t51.md:
 *
 *  - frames live on the EXTERNAL stack {SSEG, _spx} (16-bit _spx, frame pointer _bpx), so a task's stack is
 *    a block of the local RAM (pvPortMallocStack); it grows upwards (portSTACK_GROWTH = 1);
 *  - the context is the IRAM stack image, pushed in this order (33 bytes):
 *      PC(2) ACC PSW B XIE DPL DPH DPL1 DPH1 DPS DSEGL DSEGH DSEG1L DSEG1H P2 CBL
 *      __t51_p2r0 __t51_p2r1 __t51_acc1 __t51_ret2 __t51_ret3 _bpx(2) R0..R7 ucPortCritNesting
 *    plus whatever the interrupted code had on the IRAM stack below it;
 *  - the image is copied to the task's external stack at {SSEG, _spx} behind a 5-byte header
 *      [SSEGL SSEGH _spx.lo _spx.hi count] [count bytes of IRAM stack from s_SSEG]
 *    and pxTopOfStack = the header's LINEAR address (SSEG * 4096 + _spx).  Restoring reads it back through
 *    DPTR with DSEG = linear >> 12, so the task gets exactly its own SSEG and _spx again (its frames hold
 *    _bpx values relative to that SSEG);
 *  - every restore ends in RETI (clears the core's in-service flag when the switch happened in an ISR);
 *    the saved XIE.EA bit is restored, the line enables of XIE are global and left alone;
 *  - interrupts: XIE line 1 (CLINT MTIP) = tick, line 0 = EMAC, line 4 = 16550.  All three go through the
 *    same save / dispatch / restore path, so any of them may wake a task and switch at once.
 *  - CBL is part of the context: a task may be preempted inside banked code (bank stubs, tools/bankstub.py).
 */
#include <stdint.h>
#include "FreeRTOS.h"
#include "task.h"
#include "t51xu.h"
#include "con.h"

#define portLINE_YIELD  0xFF

volatile __data uint8_t ucPortCritNesting = 0x55;   /* != 0 until the first task runs */
volatile __data uint8_t ucPortYieldPending;
__data uint8_t ucPortLine;                          /* line being served (dispatcher argument) */
__data uint16_t usPortSegOld, usPortSpxOld;         /* save:    SSEG and _spx of the context block */
__data uint16_t usPortSegNew, usPortOffNew;         /* restore: DSEG / DPTR of the next block */

extern void * volatile pxCurrentTCB;

static uint32_t ulNextCmpLo, ulNextCmpHi;           /* CLINT mtimecmp, 64 bits */
#define portTICK_CLOCKS  ((uint32_t) (MTIME_HZ / configTICK_RATE_HZ))

void vPortEnterCritical(void)
{
    portDISABLE_INTERRUPTS();
    ucPortCritNesting++;
}

void vPortExitCritical(void)
{
    if (--ucPortCritNesting == 0)
        portENABLE_INTERRUPTS();
}

/* initial context: header + IRAM image as if the task had been interrupted at its first instruction,
 * pvParameters in DPL DPH __t51_ret2 __t51_ret3 (the first argument of an -mt51 function) */
StackType_t *pxPortInitialiseStack(StackType_t *pxTopOfStack, TaskFunction_t pxCode, void *pvParameters)
{
    uint32_t lin = (uint32_t) pxTopOfStack;
    uint32_t par = (uint32_t) pvParameters;
    uint16_t code = (uint16_t) pxCode;
    uint8_t *p = (uint8_t *) pxTopOfStack;
    uint8_t i;

    *p++ = (uint8_t) (lin >> 12);                   /* SSEG = the block's segment, _spx = its offset */
    *p++ = (uint8_t) (lin >> 20);
    *p++ = (uint8_t) (lin & 0x0FFF);
    *p++ = (uint8_t) ((lin >> 8) & 0x0F);
    *p++ = 33;                                      /* IRAM bytes */
    *p++ = (uint8_t) code;                          /* PC */
    *p++ = (uint8_t) (code >> 8);
    *p++ = 0;                                       /* ACC */
    *p++ = 0;                                       /* PSW */
    *p++ = 0;                                       /* B */
    *p++ = 0x80;                                    /* XIE: EA = 1 */
    *p++ = (uint8_t) par;                           /* DPL */
    *p++ = (uint8_t) (par >> 8);                    /* DPH */
    for (i = 0; i < 2 + 1 + 6 + 3; i++)             /* DPL1 DPH1 DPS DSEG(4) P2 CBL p2r0 p2r1 acc1 */
        *p++ = 0;
    *p++ = (uint8_t) (par >> 16);                   /* __t51_ret2, __t51_ret3: parameter bytes 2 and 3 */
    *p++ = (uint8_t) (par >> 24);
    *p++ = 0;                                       /* _bpx */
    *p++ = 0;
    for (i = 0; i < 8; i++)                         /* R0..R7 */
        *p++ = 0;
    *p++ = 0;                                       /* critical nesting */
    return pxTopOfStack;
}

/* task stacks: first fit in the local RAM (zero wait), the FreeRTOS heap when it is full */
#define STACK_SLOTS 6
static struct { uint16_t at, size; uint8_t used; } xSlot[STACK_SLOTS];
static uint8_t ucSlots;
static uint16_t usStackTop = LOCAL_STACK_LIN;

void *pvPortMallocStack(size_t n)
{
    void *p = NULL;
    uint8_t i;
    vTaskSuspendAll();
    for (i = 0; i < ucSlots; i++)
        if (!xSlot[i].used && xSlot[i].size >= n)
            break;
    if (i == ucSlots && i < STACK_SLOTS && usStackTop + n <= LOCAL_STACK_LIN + LOCAL_STACK_SIZE) {
        xSlot[i].at = usStackTop;
        xSlot[i].size = n;
        usStackTop += n;
        ucSlots++;
    }
    if (i < ucSlots) {
        xSlot[i].used = 1;
        p = (void *) (uint32_t) xSlot[i].at;
    }
    xTaskResumeAll();
    return p ? p : pvPortMalloc(n);
}

void vPortFreeStack(void *p)
{
    uint8_t i;
    if ((uint32_t) p >= LOCAL_STACK_LIN + LOCAL_STACK_SIZE) {
        vPortFree(p);
        return;
    }
    for (i = 0; i < ucSlots; i++)
        if (xSlot[i].at == (uint16_t) (uint32_t) p)
            xSlot[i].used = 0;
}

/* the CLINT: mtimecmp written as lo = -1, hi, lo (no spurious match in between) */
static void prvSetCmp(void)
{
    xu_wr32(CLINT_BASE + 0x4000, 0xFFFFFFFFul);
    xu_wr32(CLINT_BASE + 0x4004, ulNextCmpHi);
    xu_wr32(CLINT_BASE + 0x4000, ulNextCmpLo);
}

static void prvNextTick(void)
{
    uint32_t lo = ulNextCmpLo + portTICK_CLOCKS;
    if (lo < ulNextCmpLo)
        ulNextCmpHi++;
    ulNextCmpLo = lo;
    prvSetCmp();                                    /* clears MTIP before RETI (isa.md 9.4) */
}

/* C side of the switch, called by the assembler path with the context saved, SP at the IRAM stack base,
 * DSEG = DSEG1 = 0, DPS = 0, bank 0, EA = 0 */
void vPortSaveTop(void)
{
    *(uint32_t *) pxCurrentTCB = ((uint32_t) usPortSegOld << 12) + usPortSpxOld;
}

void vPortDispatch(void)
{
    uint8_t sw = 0;
    switch (ucPortLine) {
    case portLINE_YIELD:
        sw = 1;
        break;
    case XU_IRQ_MTIP:
        prvNextTick();
        sw = xTaskIncrementTick();
        break;
    case XU_IRQ_EMAC:
        sw = xPortEmacIrq();
        break;
    case XU_IRQ_UART:
        sw = xPortUartIrq();
        break;
    }
    if (sw || ucPortYieldPending) {
        ucPortYieldPending = 0;
        vTaskSwitchContext();
    }
}

void vPortLoadTop(void)
{
    uint32_t lin = *(uint32_t *) pxCurrentTCB;
    usPortSegNew = (uint16_t) (lin >> 12);
    usPortOffNew = (uint16_t) lin & 0x0FFF;
}

/* ---- the assembler path ---------------------------------------------------------------------------- */

void vPortRestore(void) __naked;

/* entry: return address (interrupt or LCALL) and ACC on the IRAM stack, A = line */
void vPortSave(void) __naked
{
    __asm
    push    psw
    push    b
    mov     b,a                     ; line
    mov     a,0xA8                  ; XIE
    push    acc
    clr     0xAF                    ; EA = 0 while the context moves
    push    dpl
    push    dph
    push    dpl1
    push    dph1
    push    dps
    push    dsegl
    push    dsegh
    push    dseg1l
    push    dseg1h
    push    p2
    push    cbl
    push    __t51_p2r0
    push    __t51_p2r1
    push    __t51_acc1
    push    __t51_ret2
    push    __t51_ret3
    push    _bpx
    push    (_bpx + 1)
    mov     psw,#0
    push    0x00
    push    0x01
    push    0x02
    push    0x03
    push    0x04
    push    0x05
    push    0x06
    push    0x07
    push    _ucPortCritNesting
    mov     _ucPortLine,b
    ; ---- the IRAM stack image to {SSEG, _spx}, behind the header
    mov     dps,#0
    mov     dsegl,ssegl
    mov     dsegh,ssegh
    mov     _usPortSegOld,ssegl
    mov     (_usPortSegOld + 1),ssegh
    mov     dpl,_spx
    mov     dph,(_spx + 1)
    mov     _usPortSpxOld,_spx
    mov     (_usPortSpxOld + 1),(_spx + 1)
    mov     a,ssegl
    movx    @dptr,a
    inc     dptr
    mov     a,ssegh
    movx    @dptr,a
    inc     dptr
    mov     a,_spx
    movx    @dptr,a
    inc     dptr
    mov     a,(_spx + 1)
    movx    @dptr,a
    inc     dptr
    mov     a,sp
    clr     c
    subb    a,#(s_SSEG - 1)
    movx    @dptr,a
    inc     dptr
    mov     r7,a
    mov     r0,#s_SSEG
00001$:
    mov     a,@r0
    movx    @dptr,a
    inc     dptr
    inc     r0
    djnz    r7,00001$
    mov     (_spx + 1),dph          ; the block is allocated (grows: high byte first)
    mov     _spx,dpl
    mov     sp,#(s_SSEG - 1)
    clr     a
    mov     dsegl,a
    mov     dsegh,a
    mov     dseg1l,a
    mov     dseg1h,a
    mov     dpl1,a
    mov     dph1,a
    lcall   _vPortSaveTop
    lcall   _vPortDispatch
    ljmp    _vPortRestore
    __endasm;
}

/* restore pxCurrentTCB's context; also the start of the first task */
void vPortRestore(void) __naked
{
    __asm
    lcall   _vPortLoadTop
    mov     dps,#0
    mov     dsegl,_usPortSegNew
    mov     dsegh,(_usPortSegNew + 1)
    mov     dpl,_usPortOffNew
    mov     dph,(_usPortOffNew + 1)
    movx    a,@dptr
    mov     ssegl,a
    inc     dptr
    movx    a,@dptr
    mov     ssegh,a
    inc     dptr
    movx    a,@dptr
    mov     r6,a                    ; _spx low (the block is freed: shrinks, low byte first)
    inc     dptr
    movx    a,@dptr
    mov     _spx,r6
    mov     (_spx + 1),a
    inc     dptr
    movx    a,@dptr
    mov     r7,a
    inc     dptr
    mov     r0,#s_SSEG
00002$:
    movx    a,@dptr
    mov     @r0,a
    inc     dptr
    inc     r0
    djnz    r7,00002$
    dec     r0
    mov     sp,r0
    pop     _ucPortCritNesting
    pop     0x07
    pop     0x06
    pop     0x05
    pop     0x04
    pop     0x03
    pop     0x02
    pop     0x01
    pop     0x00
    pop     (_bpx + 1)
    pop     _bpx
    pop     __t51_ret3
    pop     __t51_ret2
    pop     __t51_acc1
    pop     __t51_p2r1
    pop     __t51_p2r0
    pop     cbl                     ; executed in the common area (T5 rule)
    pop     p2
    pop     dseg1h
    pop     dseg1l
    pop     dsegh
    pop     dsegl
    pop     dps
    pop     dph1
    pop     dpl1
    pop     dph
    pop     dpl
    pop     acc                     ; saved XIE: only EA comes back
    rlc     a
    pop     b
    mov     0xAF,c
    pop     psw
    pop     acc
    reti
    __endasm;
}

void vPortYield(void) __naked
{
    __asm
    push    acc
    mov     a,#0xFF
    ljmp    _vPortSave
    __endasm;
}

void vPortIrqEmac(void) __interrupt(0) __naked
{
    __asm
    push    acc
    mov     a,#0
    ljmp    _vPortSave
    __endasm;
}

void vPortIrqTick(void) __interrupt(1) __naked
{
    __asm
    push    acc
    mov     a,#1
    ljmp    _vPortSave
    __endasm;
}

void vPortIrqUart(void) __interrupt(4) __naked
{
    __asm
    push    acc
    mov     a,#4
    ljmp    _vPortSave
    __endasm;
}

BaseType_t xPortStartScheduler(void)
{
    uint32_t lo, hi;
    portDISABLE_INTERRUPTS();
    hi = xu_rd32(CLINT_BASE + 0xBFFC);
    lo = xu_rd32(CLINT_BASE + 0xBFF8);
    ulNextCmpHi = hi;
    ulNextCmpLo = lo;
    prvNextTick();
    XIE |= (1 << XU_IRQ_MTIP);
    __asm
    ljmp    _vPortRestore
    __endasm;
    return pdTRUE;                                  /* not reached */
}

void vPortEndScheduler(void)
{
    XIE &= ~(1 << XU_IRQ_MTIP);
}

void vPortAssert(unsigned line)
{
    portDISABLE_INTERRUPTS();
    con_panic("assert", line);
}
