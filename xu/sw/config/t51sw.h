/* t51sw.h -- THE ONE PLACE for the software memory placement and SoC constants of the powerdrive image
 * (sdcc -mt51,).  Pointers are 4-byte LINEAR addresses: the compiler forms seg = lin >> 12,
 * off = lin & 0FFFh (toolchain/doc/abi-t51.md); linear L is DDR_BASE + L for L >= 10000h, and the old 64 KB
 * xdata map (local BRAM 0000h-3FFFh, windows 4000h-FFFFh) below.  Devices are NOT in the linear space:
 * they are reached through the XU data channel (xu_rd32 / xu_wr32 with physical addresses).
 *
 *   linear 0x0000_0000-0x0000_0FFF  local RAM, zero wait: the task stacks (LOCAL_STACK_*)
 *   linear 0x0000_1000-0x0000_3FFF  NOT USED: the XU answers from the local RAM only when the segment REGISTER is 0,
 *                                   and a pointer is split as seg = lin >> 12, so a pointer to 1234h (1:0234) reaches
 *                                   DDR while MOVX @DPTR with DSEG = 0 reaches the local RAM (xu (not included), space)
 *   linear 0x0000_4000-0x0000_FFFF  W0 / W1 -> the same DDR bytes a pointer reaches: statics, const data (XSEG / XISEG)
 *   linear 0x0010_0000              DDR: main's external stack, the FreeRTOS heap (TCBs, queues, lwIP), BASIC program
 *   DMA area                        EMAC rings and frame buffers (uncached alias, data channel)
 *
 * There is no data cache and no other fast RAM: every MOVX outside 0000h-0FFFh is a DDR access. */
#ifndef T51SW_H
#define T51SW_H

#define LOCAL_STACK_LIN    0x0010u                       /* the task stacks (port.c, pvPortMallocStack) */
#define LOCAL_STACK_SIZE   0x0FF0u

#define DATA_LIN           0x00100000ul
#define MAIN_XSTACK_LIN    (DATA_LIN + 0x00000ul)        /* Makefile XSTACK_SEG: main() before the scheduler, 4 KB */
#define HEAP_LIN           (DATA_LIN + 0x01000ul)        /* heap_5 region: size_t is 16 bits -> < 64 KB */
#define HEAP_SIZE          0xEFF0u
#define BASIC_RAM_LIN      (DATA_LIN + 0x10000ul)        /* BASIC program text, 48 KB */
#define BASIC_RAM_SIZE     0xC000u

/* SoC (toolchain/doc/abi-t51.md, toolchain/soc.cfg) */
#define DDR_BASE           0x80000000ul
#define DDR_UC_BASE        0xA0000000ul
#define CLINT_BASE         0x02000000ul
#define UART_BASE          0x10000000ul
#define UART_REG_SHIFT     2
#define GPIO_BASE          0x10010000ul
#define EMAC_BASE          0x10030000ul
#define EMAC_DMA_PHYS      0xAE000000ul                  /* rings + buffers: RV_DMA_UC_BASE (uncached) */

#ifndef T51_HZ
#define T51_HZ             40625000ul                    /* T51 at 40.6 MHz */
#endif
#ifndef MTIME_HZ
#define MTIME_HZ           T51_HZ                        /* CLINT mtime counts T51 clocks */
#endif
#define UART_DIV           1                             /* the 16550 is prescaled (board: PRE 22): divisor 1 = 115200 */

#endif
