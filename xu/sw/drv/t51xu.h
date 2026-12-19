/* t51xu.h -- the XU for sdcc -mt51 C (toolchain/doc/abi-t51.md): SFRs and the 32-bit data channel.
 * Devices are reached ONLY through xu_rd* / xu_wr* (physical 32-bit addresses), never through pointers. */
#ifndef T51XU_H
#define T51XU_H
#include <stdint.h>
#include "t51sw.h"

__sfr __at(0x8F) XID;
__sfr __at(0x91) XW0B0;  __sfr __at(0x92) XW0B1;  __sfr __at(0x93) XW0B2;
__sfr __at(0x94) XW1B0;  __sfr __at(0x95) XW1B1;  __sfr __at(0x96) XW1B2;
__sfr __at(0x97) XWCTL;
__sfr __at(0xA1) CBL;    __sfr __at(0xA2) CBH;    __sfr __at(0xA3) XCCTL;
__sfr __at(0xA8) XIE;    __sfr __at(0xA9) XMODE;
__sfr __at(0xB1) DSEGL;  __sfr __at(0xB2) DSEGH;
__sfr __at(0xB5) SSEGL;  __sfr __at(0xB6) SSEGH;
__sfr __at(0xD8) XSTAT;
__sfr __at(0xE1) XA0;    __sfr __at(0xE2) XA1;    __sfr __at(0xE3) XA2;    __sfr __at(0xE4) XA3;
__sfr __at(0xE5) XOFL;   __sfr __at(0xE6) XOFH;   __sfr __at(0xE7) XCMD;
__sfr __at(0xF1) XD0;    __sfr __at(0xF2) XD1;    __sfr __at(0xF3) XD2;    __sfr __at(0xF4) XD3;
__sbit __at(0xAF) XEA;

#define XU_IRQ_EMAC  0
#define XU_IRQ_MTIP  1
#define XU_IRQ_MSIP  2
#define XU_IRQ_XU    3
#define XU_IRQ_UART  4

uint32_t xu_rd32(uint32_t addr);
uint8_t  xu_rd8(uint32_t addr);
void     xu_wr32(uint32_t addr, uint32_t val);
void     xu_wr8(uint32_t addr, uint8_t val);
/* block copies between a linear buffer and a physical (uncached DDR) address, 32-bit words */
void     xu_copy_in(void *dst, uint32_t src_phys, uint16_t n);
void     xu_copy_out(uint32_t dst_phys, const void *src, uint16_t n);
#endif
