/* xu.c -- the XU data channel (XA / XCMD / XD, toolchain/doc/abi-t51.md) from C.  Every access masks EA for its few
 * clocks: the channel is one shared resource (T7).  Written in C on purpose (no dependence on where -mt51
 * puts the second argument).  T7's hand-written assembler versions are a later speed-up. */
#include "t51xu.h"

uint32_t xu_rd32(uint32_t addr)
{
    uint32_t v;
    __critical {
        XA0 = (uint8_t) addr; XA1 = (uint8_t) (addr >> 8); XA2 = (uint8_t) (addr >> 16); XA3 = (uint8_t) (addr >> 24);
        XCMD = 0x02;
        v = XD0 | ((uint16_t) XD1 << 8) | ((uint32_t) XD2 << 16) | ((uint32_t) XD3 << 24);
    }
    return v;
}

uint8_t xu_rd8(uint32_t addr)
{
    uint8_t v;
    __critical {
        XA0 = (uint8_t) addr; XA1 = (uint8_t) (addr >> 8); XA2 = (uint8_t) (addr >> 16); XA3 = (uint8_t) (addr >> 24);
        XCMD = 0x00;
        v = XD0;
    }
    return v;
}

void xu_wr32(uint32_t addr, uint32_t val)
{
    __critical {
        XA0 = (uint8_t) addr; XA1 = (uint8_t) (addr >> 8); XA2 = (uint8_t) (addr >> 16); XA3 = (uint8_t) (addr >> 24);
        XD0 = (uint8_t) val; XD1 = (uint8_t) (val >> 8); XD2 = (uint8_t) (val >> 16); XD3 = (uint8_t) (val >> 24);
        XCMD = 0x06;
    }
}

void xu_wr8(uint32_t addr, uint8_t val)
{
    __critical {
        XA0 = (uint8_t) addr; XA1 = (uint8_t) (addr >> 8); XA2 = (uint8_t) (addr >> 16); XA3 = (uint8_t) (addr >> 24);
        XD0 = val;
        XCMD = 0x04;
    }
}

/* n rounded up to whole words; XCMD 22h / 26h = word load / store with XA post-increment */
void xu_copy_in(void *dst, uint32_t src, uint16_t n)
{
    uint8_t *d = dst;
    n = (n + 3) >> 2;
    while (n--) {
        __critical {
            XA0 = (uint8_t) src; XA1 = (uint8_t) (src >> 8); XA2 = (uint8_t) (src >> 16); XA3 = (uint8_t) (src >> 24);
            XCMD = 0x02;
            d[0] = XD0; d[1] = XD1; d[2] = XD2; d[3] = XD3;
        }
        d += 4;
        src += 4;
    }
}

void xu_copy_out(uint32_t dst, const void *src, uint16_t n)
{
    const uint8_t *s = src;
    n = (n + 3) >> 2;
    while (n--) {
        __critical {
            XA0 = (uint8_t) dst; XA1 = (uint8_t) (dst >> 8); XA2 = (uint8_t) (dst >> 16); XA3 = (uint8_t) (dst >> 24);
            XD0 = s[0]; XD1 = s[1]; XD2 = s[2]; XD3 = s[3];
            XCMD = 0x06;
        }
        s += 4;
        dst += 4;
    }
}
