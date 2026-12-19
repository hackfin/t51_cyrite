/* main.c -- powerdrive software image, t51 mode (sdcc -mt51): FreeRTOS + lwIP + telnet + the BASIC
 * calculator.  Boot log and the calculator on the 16550; the same calculator over telnet (port 23). */
#include <stdint.h>
#include "FreeRTOS.h"
#include "task.h"
#include "t51xu.h"
#include "con.h"
#include "t51sw.h"

void net_init(void);
void calc_task(void *arg);

/* before SDCC's variable initialisation (toolchain/doc/abi-t51.md): mode, banks, windows.  The windows make linear
 * 4000h-FFFFh (statics above the 16 KB local BRAM) the same DDR bytes a far pointer reaches (DDR + linear). */
unsigned char __sdcc_external_startup(void)
{
    /* the XU's mode: without MODE = t51 it raises no interrupt at all (int_trig = 0).  A wrong XU or a loader that
     * asked for the polled mode (MODEREQ = 0) stops here. */
    if (XID != 0x51 || !(XMODE & 0x40))
        for (;;) ;
    XMODE = 0x81;                       /* MODE = t51, LOCK (until the T51 is reset) */
    XIE = 0;
    CBL = 0;
    CBH = 0;
    XW0B0 = (uint8_t) ((DDR_BASE + 0x4000) >> 14);  XW0B1 = (uint8_t) ((DDR_BASE + 0x4000) >> 22);
    XW0B2 = (uint8_t) ((DDR_BASE + 0x4000) >> 30);
    XW1B0 = (uint8_t) ((DDR_BASE + 0x8000) >> 15);  XW1B1 = (uint8_t) ((DDR_BASE + 0x8000) >> 23);
    XW1B2 = (uint8_t) ((DDR_BASE + 0x8000) >> 31);
    XWCTL = 0x03;
    return 0;
}

static const HeapRegion_t regions[] = {
    { (uint8_t *) HEAP_LIN, HEAP_SIZE },
    { NULL, 0 }
};

void vApplicationMallocFailedHook(void)
{
    con_panic("malloc", 0);
}

void main(void)
{
    uart_init();
    con_printf("\npowerdrive T51 (t51 mode, sdcc -mt51)  XID %x  FreeRTOS " tskKERNEL_VERSION_NUMBER " + lwIP\n", XID);
    vPortDefineHeapRegions(regions);
    con_printf("heap %u bytes @ %lx\n", (unsigned) xPortGetFreeHeapSize(), HEAP_LIN);
    term_init();
    net_init();
    xTaskCreate(calc_task, "calc", 1280, NULL, 2, NULL);
    vTaskStartScheduler();
    con_panic("scheduler", 0);
}
