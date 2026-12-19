/* con.h -- the console: 16550 UART (boot log, polled output) and the terminal fan-out used by the
 * calculator (UART + the telnet session, one shared input queue). */
#ifndef CON_H
#define CON_H
#include <stdint.h>

void uart_init(void);
void uart_putc(char c);
int  uart_getc_poll(void);                 /* -1: nothing */

void con_putc(char c);                     /* UART only (boot log), '\n' -> CR LF */
void con_puts(const char *s);
void con_printf(const char *fmt, ...);     /* %c %s %d %u %x %ld %lu %lx %02x-style widths */
void con_panic(const char *what, unsigned line);

/* terminal = what the calculator talks to */
void term_init(void);                      /* after the scheduler objects exist */
void term_write(const char *s, uint16_t n);
void term_puts(const char *s);
void term_putc(char c);
int  term_getc(void);                      /* blocks */
uint8_t term_break(void);                  /* 1 once after a Ctrl-C (the queue is emptied); takes no other key */
void term_break_done(void);                /* the Ctrl-C was read as a key */
void term_rx(char c);                      /* from a task (telnet) */
uint8_t term_rx_isr(char c);               /* from the UART ISR: 1 = a task woke */
void term_flush(void);

/* the telnet side registers its sink */
extern void (*term_net_sink)(const char *s, uint16_t n);
extern void (*term_net_flush)(void);             /* hand the buffered output to the network */
#endif
