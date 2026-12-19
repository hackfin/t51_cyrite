/* calc.c -- the calculator front end of the BASIC: a framed VT100 "LCD" of 4 x 24 characters, a status
 * line (angle mode, memory, program lines), a soft-key row RUN PRGM CLR MEM (F1-F4), immediate results
 * right-aligned like on a pocket calculator; and a plain-text mode for dumb terminals (PLAIN / LCD).
 *
 *   +--------------------------+
 *   | T51-52 BASIC    DEG  M  P|        status: DEG|RAD, M when memory != 0, P when a program is stored
 *   |--------------------------|
 *   |1+2*3                     |        LCD row 1..4 (scrolls); the last row is the entry line
 *   |                         7|
 *   |SQR(2)                    |
 *   |                  1.414214|
 *   +--------------------------+
 *    [RUN] [PRGM] [CLR] [MEM]
 *
 * Keys: Enter evaluates / stores a line, BS / DEL edit, F1 RUN, F2 PRGM (LIST), F3 CLR, F4 MEM (M = ANS),
 * Ctrl-L redraws, Ctrl-C stops a running program.  Both terminals (UART and telnet) see the same screen. */
#include <stdint.h>
#include "basic.h"
#include "con.h"
#include "FreeRTOS.h"
#include "task.h"

#define W     24
#define ROWS  4
#define TOP   2                                  /* screen row of the frame */
#define LEFT  3

static char lcd[ROWS][W + 1];
static uint8_t col;                              /* output column on the last LCD row (PRINT) */
static char line[64];
static uint8_t llen;
static uint8_t brk;
static char obuf[48];

/* ---- VT100 output -------------------------------------------------------------------------------- */
static void at(uint8_t r, uint8_t c)
{
    uint8_t k = 0;
    obuf[k++] = 27;
    obuf[k++] = '[';
    if (r >= 10)
        obuf[k++] = '0' + r / 10;
    obuf[k++] = '0' + r % 10;
    obuf[k++] = ';';
    if (c >= 10)
        obuf[k++] = '0' + c / 10;
    obuf[k++] = '0' + c % 10;
    obuf[k++] = 'H';
    term_write(obuf, k);
}

static void hline(char e, char m)
{
    uint8_t i;
    obuf[0] = e;
    for (i = 1; i <= W + 2; i++)
        obuf[i] = m;
    obuf[W + 3] = e;
    term_write(obuf, W + 4);
}

static void draw_status(void)
{
    uint8_t i;
    at(TOP + 1, LEFT);
    term_write("| T51-52 BASIC   ", 17);
    term_puts(bas_deg ? "DEG" : "RAD");
    term_puts(bas_var['M' - 'A'] != 0 ? "  M " : "    ");
    term_puts(bas_nlines ? "P" : " ");
    for (i = 0; i < W + 2 - 16 - 3 - 4 - 1; i++)
        term_putc(' ');
    term_putc('|');
}

static void draw_row(uint8_t r)
{
    uint8_t i;
    at(TOP + 3 + r, LEFT);
    term_write("| ", 2);
    for (i = 0; i < W && lcd[r][i]; i++)
        ;
    term_write(lcd[r], i);
    for (; i < W; i++)
        term_putc(' ');
    term_write(" |", 2);
}

static void place_cursor(void)
{
    uint8_t c = llen < W ? llen : W - 1;
    at(TOP + 3 + ROWS - 1, LEFT + 2 + c);
}

static void redraw(void)
{
    uint8_t r;
    if (!bas_lcd)
        return;
    term_puts("\033[2J");
    at(TOP, LEFT);
    hline('+', '-');
    draw_status();
    at(TOP + 2, LEFT);
    hline('|', '-');
    for (r = 0; r < ROWS; r++)
        draw_row(r);
    at(TOP + 3 + ROWS, LEFT);
    hline('+', '-');
    at(TOP + 4 + ROWS, LEFT + 1);
    term_puts("\033[7m RUN \033[0m \033[7m PRGM \033[0m \033[7m CLR \033[0m \033[7m MEM \033[0m");
    at(TOP + 5 + ROWS, LEFT + 1);
    term_puts("F1-F4  ^L redraw  PLAIN");
    place_cursor();
}

static void scroll(void)
{
    uint8_t r, i;
    for (r = 0; r < ROWS - 1; r++)
        for (i = 0; i <= W; i++)
            lcd[r][i] = lcd[r + 1][i];
    lcd[ROWS - 1][0] = 0;
    col = 0;
}

static void lcd_refresh(void)
{
    uint8_t r;
    for (r = 0; r < ROWS; r++)
        draw_row(r);
    draw_status();
    place_cursor();
}

/* ---- the ui_* interface of basic.c ---------------------------------------------------------------- */
void ui_print(const char *s)
{
    if (!bas_lcd) {
        term_puts(s);
        return;
    }
    while (*s) {
        if (col == W)
            scroll();
        lcd[ROWS - 1][col++] = *s++;
        lcd[ROWS - 1][col] = 0;
    }
}

void ui_newline(void)
{
    if (!bas_lcd) {
        term_puts("\r\n");
        return;
    }
    scroll();
    lcd_refresh();
}

void ui_result(const char *s)
{
    uint8_t n = 0, i;
    while (s[n])
        n++;
    if (n > W)
        n = W;
    if (!bas_lcd) {
        for (i = n; i < W; i++)
            term_putc(' ');
        term_puts(s);
        term_puts("\r\n");
        return;
    }
    if (col)
        scroll();
    for (i = 0; i < W - n; i++)
        lcd[ROWS - 1][i] = ' ';
    for (i = 0; i < n; i++)
        lcd[ROWS - 1][W - n + i] = s[i];
    lcd[ROWS - 1][W] = 0;
    scroll();
}

void ui_error(const char *s)
{
    ui_print("? ");
    ui_print(s);
    if (bas_lcd)
        scroll();
    else
        term_puts("\r\n");
}

void ui_cls(void)
{
    uint8_t r;
    for (r = 0; r < ROWS; r++)
        lcd[r][0] = 0;
    col = 0;
    if (bas_lcd)
        lcd_refresh();
}

void ui_mode(void)
{
    if (bas_lcd)
        redraw();
}

/* ---- keyboard ----------------------------------------------------------------------------------- */
#define K_F1 0x101
#define K_F2 0x102
#define K_F3 0x103
#define K_F4 0x104

static int key(void)
{
    int c = term_getc();
    if (c != 27)
        return c;
    c = term_getc();                             /* ESC O P..S, ESC [ 1 1..4 ~ */
    if (c == 'O') {
        c = term_getc();
        return c >= 'P' && c <= 'S' ? K_F1 + c - 'P' : -1;
    }
    if (c == '[') {
        int a = term_getc(), b;
        if (a != '1')
            return -1;
        b = term_getc();
        if (term_getc() != '~')
            return -1;
        return b >= '1' && b <= '4' ? K_F1 + b - '1' : -1;
    }
    return -1;
}

uint8_t ui_break(void)
{
    if (term_break())
        brk = 1;
    return brk;
}

static void show_entry(void)
{
    uint8_t i, s = llen > W - 1 ? llen - (W - 1) : 0;
    if (!bas_lcd)
        return;
    for (i = 0; s + i < llen; i++)
        lcd[ROWS - 1][i] = line[s + i];
    lcd[ROWS - 1][i] = 0;
    draw_row(ROWS - 1);
    place_cursor();
}

/* read one line into `line` (llen); returns the terminating key */
static int read_line(void)
{
    llen = 0;
    line[0] = 0;
    if (bas_lcd) {
        lcd[ROWS - 1][0] = 0;
        show_entry();
    }
    for (;;) {
        int c = key();
        if (c == '\r' || c == K_F1 || c == K_F2 || c == K_F3 || c == K_F4) {
            line[llen] = 0;
            if (!bas_lcd)
                term_puts("\r\n");
            return c;
        }
        if (c == 12) {
            redraw();
            show_entry();
        } else if (c == 8 || c == 127) {
            if (llen) {
                llen--;
                if (bas_lcd)
                    show_entry();
                else
                    term_puts("\b \b");
            }
        } else if (c == 3) {
            term_break_done();
            brk = 1;                             /* INPUT ends its program; the prompt clears it */
            llen = 0;
            line[0] = 0;
            if (!bas_lcd)
                term_puts("^C\r\n");
            return '\r';
        } else if ((c >= ' ' && c < 0x7f) || (c >= 0x80 && c < 0x100)) {
            if (llen < sizeof line - 1) {
                line[llen++] = (char) c;
                if (bas_lcd) {
                    if (llen < W) {
                        term_putc((char) c);
                        lcd[ROWS - 1][llen - 1] = (char) c;
                        lcd[ROWS - 1][llen] = 0;
                    } else
                        show_entry();
                } else
                    term_putc((char) c);
            }
        }
    }
}

int8_t ui_input(char *buf, uint8_t max, const char *prompt)
{
    uint8_t i;
    ui_print(prompt);
    ui_print(" ");
    if (bas_lcd)
        lcd_refresh();
    read_line();
    if (brk)
        return -1;
    for (i = 0; i < max && line[i]; i++)
        buf[i] = line[i];
    buf[i] = 0;
    if (bas_lcd)
        scroll();
    return 0;
}

void calc_task(void *arg)
{
    (void) arg;
    bas_init();
    if (!bas_lcd)
        term_puts("T51-52 BASIC calculator\r\n");
    redraw();
    for (;;) {
        int k;
        if (!bas_lcd)
            term_puts("> ");
        k = read_line();
        brk = 0;
        if (k == K_F1)
            bas_line("RUN");
        else if (k == K_F2)
            bas_line("LIST");
        else if (k == K_F3) {
            ui_cls();
            continue;
        } else if (k == K_F4) {
            bas_var['M' - 'A'] = bas_ans;
            draw_status();
            place_cursor();
            continue;
        } else {
            if (bas_lcd && llen)
                scroll();
            bas_line(line);
        }
        if (bas_lcd)
            lcd_refresh();
    }
}

/* a new telnet session: show the screen */
void calc_redraw(void)
{
    term_rx(12);
}
