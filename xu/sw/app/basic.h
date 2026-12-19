/* basic.h -- a small BASIC in the spirit of BASIC-52, behind a calculator front end (calc.c).
 * Numbers are SDCC's 32-bit IEEE float (shown with 7 significant digits); variables A-Z, ANS, M is the
 * calculator memory (an ordinary variable). */
#ifndef BASIC_H
#define BASIC_H
#include <stdint.h>

typedef float num;

void    bas_init(void);
void    bas_line(char *line);            /* one entered line: program line, command, statement or expression */
uint8_t bas_fmt(num v, char *buf);       /* 7 significant digits, returns length */

extern num     bas_ans;
extern num     bas_var[26];
extern uint8_t bas_deg;                  /* 1 = DEG, 0 = RAD */
extern uint8_t bas_lcd;                  /* 1 = framed LCD, 0 = plain text */
extern uint16_t bas_nlines;              /* program lines */

/* provided by the front end */
void    ui_print(const char *s);         /* PRINT text, no newline */
void    ui_newline(void);
void    ui_result(const char *s);        /* right-aligned result of an immediate expression */
void    ui_error(const char *s);
int8_t  ui_input(char *buf, uint8_t max, const char *prompt);  /* INPUT: -1 = break */
uint8_t ui_break(void);                  /* Ctrl-C seen while a program runs */
void    ui_cls(void);
void    ui_mode(void);                   /* bas_lcd / bas_deg changed: redraw */
#endif
