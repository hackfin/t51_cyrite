/* con.c -- 16550 console and the terminal fan-out (con.h).  Register access only here and in uart_*. */
#include <stdarg.h>
#include "t51xu.h"
#include "con.h"
#include "FreeRTOS.h"
#include "task.h"
#include "queue.h"

#define UREG(n)   (UART_BASE + ((uint32_t) (n) << UART_REG_SHIFT))
#define U_RBR 0
#define U_THR 0
#define U_IER 1
#define U_IIR 2
#define U_FCR 2
#define U_LCR 3
#define U_LSR 5
#define U_DLL 0
#define U_DLM 1

void uart_init(void)
{
    xu_wr8(UREG(U_LCR), 0x83);
    xu_wr8(UREG(U_DLL), UART_DIV);
    xu_wr8(UREG(U_DLM), 0);
    xu_wr8(UREG(U_LCR), 0x03);                     /* 8N1 */
    xu_wr8(UREG(U_FCR), 0x07);                     /* FIFOs on, cleared */
    xu_wr8(UREG(U_IER), 0x00);
}

void uart_putc(char c)
{
    while (!(xu_rd8(UREG(U_LSR)) & 0x20))
        ;
    xu_wr8(UREG(U_THR), (uint8_t) c);
}

int uart_getc_poll(void)
{
    if (xu_rd8(UREG(U_LSR)) & 0x01)
        return xu_rd8(UREG(U_RBR));
    return -1;
}

void con_putc(char c)
{
    if (c == '\n')
        uart_putc('\r');
    uart_putc(c);
}

void con_puts(const char *s)
{
    while (*s)
        con_putc(*s++);
}

static void out_num(uint32_t v, uint8_t base, uint8_t width, char pad, uint8_t neg)
{
    char b[12];
    uint8_t n = 0;
    do {
        uint8_t d = (uint8_t) (v % base);
        b[n++] = d < 10 ? '0' + d : 'a' + d - 10;
        v /= base;
    } while (v);
    if (neg)
        b[n++] = '-';
    while (width > n) {
        con_putc(pad);
        width--;
    }
    while (n)
        con_putc(b[--n]);
}

void con_printf(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    while (*fmt) {
        char c = *fmt++;
        uint8_t lng = 0, width = 0;
        char pad = ' ';
        if (c != '%') {
            con_putc(c);
            continue;
        }
        if (*fmt == '0') {
            pad = '0';
            fmt++;
        }
        while (*fmt >= '0' && *fmt <= '9')
            width = width * 10 + (*fmt++ - '0');
        if (*fmt == 'l') {
            lng = 1;
            fmt++;
        }
        c = *fmt++;
        if (c == 's')
            con_puts(va_arg(ap, char *));
        else if (c == 'c')
            con_putc((char) va_arg(ap, int));
        else if (c == 'd' || c == 'u' || c == 'x') {
            uint32_t v;
            uint8_t neg = 0;
            if (lng)
                v = va_arg(ap, uint32_t);
            else
                v = (uint16_t) va_arg(ap, int);
            if (c == 'd') {
                if (lng ? (int32_t) v < 0 : (int16_t) v < 0) {
                    neg = 1;
                    v = lng ? (uint32_t) -(int32_t) v : (uint16_t) -(int16_t) v;
                }
            }
            out_num(v, c == 'x' ? 16 : 10, width, pad, neg);
        } else
            con_putc(c);
    }
    va_end(ap);
}

void con_panic(const char *what, unsigned line)
{
    XEA = 0;
    con_printf("\n*** PANIC %s %u\n", what, line);
    for (;;)
        ;
}

/* ---- terminal ------------------------------------------------------------------------------------ */
static QueueHandle_t qIn;
void (*term_net_sink)(const char *s, uint16_t n);
void (*term_net_flush)(void);

void term_flush(void)                      /* 3-byte pointer: the tcpip thread may clear it meanwhile */
{
    void (*f)(void);
    taskENTER_CRITICAL();
    f = term_net_flush;
    taskEXIT_CRITICAL();
    if (f)
        f();
}

void term_init(void)
{
    qIn = xQueueCreate(250, 1);                    /* UBaseType_t is 8 bits: at most 255 */
    xu_wr8(UREG(U_IER), 0x01);                     /* RX interrupt */
    XIE |= 1 << XU_IRQ_UART;
}

void term_write(const char *s, uint16_t n)
{
    uint16_t i;
    void (*sink)(const char *s, uint16_t n);
    taskENTER_CRITICAL();
    sink = term_net_sink;
    taskEXIT_CRITICAL();
    /* one terminal at a time: the polled UART (87 us a character, no FIFO) would delay every telnet answer */
    if (sink)
        sink(s, n);
    else
        for (i = 0; i < n; i++)
            uart_putc(s[i]);
}

void term_puts(const char *s)
{
    const char *e = s;
    while (*e)
        e++;
    term_write(s, (uint16_t) (e - s));
}

void term_putc(char c)
{
    term_write(&c, 1);
}

int term_getc(void)
{
    char c;
    term_flush();
    xQueueReceive(qIn, &c, portMAX_DELAY);
    return (uint8_t) c;
}

/* Ctrl-C is noted where the keys arrive, so asking for it takes no other key out of the queue (a key typed while an
 * answer was drawn or a program ran was lost) */
static volatile uint8_t brk_seen;

uint8_t term_break(void)
{
    term_flush();
    if (!brk_seen)
        return 0;
    brk_seen = 0;
    xQueueReset(qIn);                              /* what was typed before the Ctrl-C goes with it */
    return 1;
}

void term_break_done(void)
{
    brk_seen = 0;
}

void term_rx(char c)
{
    if (c == 3)
        brk_seen = 1;
    xQueueSend(qIn, &c, 0);
}

uint8_t term_rx_isr(char c)
{
    BaseType_t w = pdFALSE;
    if (c == 3)
        brk_seen = 1;
    xQueueSendFromISR(qIn, &c, &w);
    return w;
}

uint8_t xPortUartIrq(void)
{
    uint8_t w = 0;
    int c;
    while ((c = uart_getc_poll()) >= 0)
        w |= term_rx_isr((char) c);
    return w;
}
