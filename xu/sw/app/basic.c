/* basic.c -- the interpreter (basic.h).  Own code, BSD-2-Clause style permissive (see the Makefile header).
 *
 * The program is kept as text, one record per line in BASIC_RAM (DDR):
 *     [line lo][line hi][len][text ... 0]        sorted by line number, len = strlen(text) + 1
 * and interpreted directly from the text (no tokenizer: small, and fast enough at ~2.5 M T51 instr/s for a
 * calculator).  Statements: PRINT IF/THEN GOTO GOSUB RETURN FOR/TO/STEP NEXT INPUT LET END STOP REM CLS
 * plus the commands RUN LIST NEW DEG RAD LCD PLAIN.  Functions: SIN COS TAN ATN LN LOG SQR EXP ABS INT
 * SGN RND, constants PI (also the UTF-8 pi sign) and ANS.  Operators: ^ * / + - = <> < > <= >= NOT AND OR.
 * Errors set `err` and unwind by returning (no setjmp). */
#include <math.h>
#include "basic.h"
#include "t51sw.h"

num     bas_ans;
num     bas_var[26];
uint8_t bas_deg = 1;
uint8_t bas_lcd = 1;
uint16_t bas_nlines;

#define PROG     ((uint8_t *) BASIC_RAM_LIN)
static uint16_t prog_len;               /* bytes used */

static const char *tp;                  /* text pointer */
static uint8_t *cur;                    /* current program line record, 0 = immediate */
static uint8_t jumped, running;
static const char *err;

#define NFOR 8
#define NGOSUB 8
static struct { uint8_t v; num lim, step; uint8_t *line; const char *pos; } fstk[NFOR];
static struct { uint8_t *line; const char *pos; } gstk[NGOSUB];
static uint8_t nfor, ngosub;
static char ibuf[40];
static char nbuf[16];

static num expr(void);
static void statement(void);

/* ---- small helpers ------------------------------------------------------------------------------- */
static void error(const char *e)
{
    if (!err)
        err = e;
}

static void skip(void)
{
    while (*tp == ' ')
        tp++;
}

static uint8_t is_alpha(char c) { return c >= 'A' && c <= 'Z'; }
static uint8_t is_digit(char c) { return c >= '0' && c <= '9'; }

/* the word at tp equals k (and is not followed by another letter): consume it */
static uint8_t word(const char *k)
{
    const char *p;
    skip();
    p = tp;
    while (*k) {
        if (*p != *k)
            return 0;
        p++;
        k++;
    }
    if (is_alpha(*p))
        return 0;
    tp = p;
    return 1;
}

static uint8_t accept(char c)
{
    skip();
    if (*tp == c) {
        tp++;
        return 1;
    }
    return 0;
}

static void expect(char c)
{
    if (!accept(c))
        error("SYNTAX");
}

static num pow10i(int8_t e)
{
    num r = 1, b = 10;
    uint8_t n = e < 0 ? -e : e;
    while (n--)
        r *= b;
    return e < 0 ? 1 / r : r;
}

static num number(void)
{
    num v = 0;
    int8_t sc = 0, ex = 0, es = 1;
    while (is_digit(*tp))
        v = v * 10 + (*tp++ - '0');
    if (*tp == '.') {
        tp++;
        while (is_digit(*tp)) {
            v = v * 10 + (*tp++ - '0');
            sc--;
        }
    }
    if (*tp == 'E' && (is_digit(tp[1]) || ((tp[1] == '-' || tp[1] == '+') && is_digit(tp[2])))) {
        tp++;
        if (*tp == '-') {
            es = -1;
            tp++;
        } else if (*tp == '+')
            tp++;
        while (is_digit(*tp))
            ex = ex * 10 + (*tp++ - '0');
    }
    return v * pow10i(sc + es * ex);
}

uint8_t bas_fmt(num v, char *b)
{
    char d[8];
    uint32_t m;
    int8_t e = 0, i, n;
    uint8_t k = 0, neg = 0;
    num a = v, s;

    if (a != a || a > 3.4e38f || a < -3.4e38f) {
        b[0] = 'E'; b[1] = 'R'; b[2] = 'R'; b[3] = 0;
        return 3;
    }
    if (a == 0) {
        b[0] = '0';
        b[1] = 0;
        return 1;
    }
    if (a < 0) {
        neg = 1;
        a = -a;
    }
    /* 10^e <= a < 10^(e + 1), then seven digits from ONE scaling: the powers up to 10^10 are exact in a float, so
     * every integer below 10^7 comes out exact (repeated / 10 printed 5390 as 5390.001) */
    if (a >= 1) {
        for (s = 1; a >= s * 10; s *= 10)
            e++;
        s = e <= 6 ? a * pow10i(6 - e) : a / pow10i(e - 6);
    } else {
        for (s = a; s < 1; s *= 10)
            e--;
        s = e >= -30 ? a * pow10i(6 - e) : s * 1000000.0f;      /* 10^37: near the float's end */
    }
    m = (uint32_t) s;
    if (s - (num) m >= 0.5f)                        /* s + 0.5 itself rounds above 2^23 */
        m++;
    if (m >= 10000000ul) {
        m /= 10;
        e++;
    } else if (m < 1000000ul) {
        m *= 10;
        e--;
    }
    for (i = 6; i >= 0; i--) {
        d[i] = '0' + (uint8_t) (m % 10);
        m /= 10;
    }
    for (n = 7; n > 1 && d[n - 1] == '0'; n--)     /* significant digits */
        ;
    if (neg)
        b[k++] = '-';
    if (e >= 0 && e < 7) {
        for (i = 0; i <= e; i++)
            b[k++] = i < n ? d[i] : '0';
        if (n > e + 1) {
            b[k++] = '.';
            for (; i < n; i++)
                b[k++] = d[i];
        }
    } else if (e < 0 && e >= -4) {
        b[k++] = '0';
        b[k++] = '.';
        for (i = -1; i > e; i--)
            b[k++] = '0';
        for (i = 0; i < n; i++)
            b[k++] = d[i];
    } else {
        b[k++] = d[0];
        if (n > 1) {
            b[k++] = '.';
            for (i = 1; i < n; i++)
                b[k++] = d[i];
        }
        b[k++] = 'E';
        if (e < 0) {
            b[k++] = '-';
            e = -e;
        }
        if (e >= 10)
            b[k++] = '0' + e / 10;
        b[k++] = '0' + e % 10;
    }
    b[k] = 0;
    return k;
}

/* ---- program store ------------------------------------------------------------------------------- */
static uint16_t lnum(uint8_t *r) { return r[0] | (uint16_t) r[1] << 8; }
static uint8_t *lnext(uint8_t *r) { return r + 3 + r[2]; }
static uint8_t *lend(void) { return PROG + prog_len; }

static uint8_t *lfind(uint16_t n)       /* first record with number >= n */
{
    uint8_t *r = PROG;
    while (r < lend() && lnum(r) < n)
        r = lnext(r);
    return r;
}

static void lstore(uint16_t n, const char *text)
{
    uint8_t *r = lfind(n), *e;
    uint16_t len = 0, i;
    while (text[len])
        len++;
    if (r < lend() && lnum(r) == n) {   /* delete the old one */
        uint16_t gone = 3 + r[2];
        for (e = r; e + gone < lend(); e++)
            *e = e[gone];
        prog_len -= gone;
        bas_nlines--;
    }
    if (!len)
        return;
    if (len > 250 || prog_len + len + 4 > BASIC_RAM_SIZE) {
        error("MEMORY");
        return;
    }
    for (e = lend() - 1 + len + 4; e >= r + len + 4; e--)   /* open a gap */
        *e = e[-(int16_t) (len + 4)];
    r[0] = (uint8_t) n;
    r[1] = (uint8_t) (n >> 8);
    r[2] = (uint8_t) (len + 1);
    for (i = 0; i <= len; i++)
        r[3 + i] = text[i];
    prog_len += len + 4;
    bas_nlines++;
}

static void jump(uint16_t n)
{
    uint8_t *r = lfind(n);
    if (r >= lend() || lnum(r) != n) {
        error("NO LINE");
        return;
    }
    cur = r;
    tp = (const char *) r + 3;
    jumped = 1;
}

/* ---- expressions ---------------------------------------------------------------------------------- */
static num torad(num x) { return bas_deg ? x * (3.14159265f / 180) : x; }

static num func(uint8_t f)
{
    num x;
    expect('(');
    x = expr();
    expect(')');
    if (err)
        return 0;
    switch (f) {
    case 0: return sinf(torad(x));
    case 1: return cosf(torad(x));
    case 2: return tanf(torad(x));
    case 3: x = atanf(x); return bas_deg ? x * (180 / 3.14159265f) : x;
    case 4: if (x <= 0) { error("DOMAIN"); return 0; } return logf(x);
    case 5: if (x <= 0) { error("DOMAIN"); return 0; } return log10f(x);
    case 6: if (x < 0) { error("DOMAIN"); return 0; } return sqrtf(x);
    case 7: return expf(x);
    case 8: return fabsf(x);
    case 9: return floorf(x);
    case 10: return x > 0 ? 1 : x < 0 ? -1 : 0;
    }
    return 0;
}

static const char *const fnames[] = { "SIN", "COS", "TAN", "ATN", "LN", "LOG", "SQR", "EXP", "ABS", "INT", "SGN", 0 };
static uint16_t rnd_state = 12345;

static num atom(void)
{
    uint8_t i;
    num v;
    skip();
    if (is_digit(*tp) || *tp == '.')
        return number();
    if (accept('(')) {
        v = expr();
        expect(')');
        return v;
    }
    if ((uint8_t) tp[0] == 0xCF && (uint8_t) tp[1] == 0x80) {    /* UTF-8 pi */
        tp += 2;
        return 3.14159265f;
    }
    for (i = 0; fnames[i]; i++)
        if (word(fnames[i]))
            return func(i);
    if (word("PI"))
        return 3.14159265f;
    if (word("ANS"))
        return bas_ans;
    if (word("RND")) {
        rnd_state = rnd_state * 25173u + 13849u;
        return rnd_state / 65536.0f;
    }
    if (is_alpha(*tp) && !is_alpha(tp[1]))
        return bas_var[*tp++ - 'A'];
    error("SYNTAX");
    return 0;
}

static num unary(void);

static num power(void)
{
    num b = atom();
    if (accept('^')) {
        num e = unary();
        if (err)
            return 0;
        if (e == floorf(e) && fabsf(e) < 64) {   /* integer powers exactly, negative bases too */
            int8_t n = (int8_t) e;
            num r = 1;
            uint8_t k = n < 0 ? -n : n;
            while (k--)
                r *= b;
            return n < 0 ? 1 / r : r;
        }
        if (b < 0) {
            error("DOMAIN");
            return 0;
        }
        return b == 0 ? 0 : expf(e * logf(b));
    }
    return b;
}

static num unary(void)
{
    if (accept('-'))
        return -unary();
    if (accept('+'))
        return unary();
    return power();
}

static num term(void)
{
    num v = unary();
    for (;;) {
        if (accept('*'))
            v *= unary();
        else if (accept('/')) {
            num d = unary();
            if (d == 0) {
                error("DIV BY 0");
                return 0;
            }
            v /= d;
        } else
            return v;
    }
}

static num sum(void)
{
    num v = term();
    for (;;) {
        if (accept('+'))
            v += term();
        else if (accept('-'))
            v -= term();
        else
            return v;
    }
}

static num rel(void)
{
    num a = sum(), b;
    skip();
    if (tp[0] == '<' && tp[1] == '>') { tp += 2; b = sum(); return a != b; }
    if (tp[0] == '<' && tp[1] == '=') { tp += 2; b = sum(); return a <= b; }
    if (tp[0] == '>' && tp[1] == '=') { tp += 2; b = sum(); return a >= b; }
    if (accept('<')) { b = sum(); return a < b; }
    if (accept('>')) { b = sum(); return a > b; }
    if (accept('=')) { b = sum(); return a == b; }
    return a;
}

static num lnot(void)
{
    if (word("NOT"))
        return lnot() == 0;
    return rel();
}

static num land(void)
{
    num v = lnot();
    while (word("AND")) {
        num w = lnot();
        v = v != 0 && w != 0;
    }
    return v;
}

static num expr(void)
{
    num v = land();
    while (word("OR")) {
        num w = land();
        v = v != 0 || w != 0;
    }
    return v;
}

/* ---- statements ----------------------------------------------------------------------------------- */
static uint8_t var(void)
{
    skip();
    if (is_alpha(*tp) && !is_alpha(tp[1]))
        return *tp++ - 'A';
    error("SYNTAX");
    return 0;
}

static uint8_t at_end(void)
{
    skip();
    return *tp == 0 || *tp == ':';
}

static void st_print(void)
{
    uint8_t nl = 1;
    while (!at_end() && !err) {
        nl = 1;
        if (*tp == '"') {
            uint8_t k = 0;
            tp++;
            while (*tp && *tp != '"') {
                nbuf[k++] = *tp++;
                if (k == sizeof nbuf - 1) {
                    nbuf[k] = 0;
                    ui_print(nbuf);
                    k = 0;
                }
            }
            if (*tp == '"')
                tp++;
            nbuf[k] = 0;
            ui_print(nbuf);
        } else {
            num v = expr();
            if (err)
                return;
            bas_fmt(v, nbuf);
            ui_print(nbuf);
        }
        if (accept(';'))
            nl = 0;
        else if (accept(',')) {
            ui_print(" ");
            nl = 0;
        } else
            break;
    }
    if (nl)
        ui_newline();
}

static void st_list(void)
{
    uint8_t *r;
    for (r = PROG; r < lend() && !err; r = lnext(r)) {
        bas_fmt(lnum(r), nbuf);
        ui_print(nbuf);
        ui_print(" ");
        ui_print((const char *) r + 3);
        ui_newline();
        if (ui_break())
            break;
    }
}

static void run_loop(void)
{
    running = 1;
    while (running && !err) {
        if (ui_break()) {
            error("BREAK");
            break;
        }
        jumped = 0;
        statement();
        if (err || !running)
            break;
        if (jumped)
            continue;
        skip();
        if (*tp == ':') {
            tp++;
            continue;
        }
        if (*tp) {
            error("SYNTAX");
            break;
        }
        if (!cur)
            break;                              /* end of an immediate line */
        cur = lnext(cur);
        if (cur >= lend())
            break;
        tp = (const char *) cur + 3;
    }
    running = 0;
}

static void st_run(void)
{
    uint8_t i;
    for (i = 0; i < 26; i++)
        bas_var[i] = 0;
    nfor = ngosub = 0;
    if (!prog_len) {
        running = 0;
        return;
    }
    cur = PROG;
    tp = (const char *) cur + 3;
    jumped = 1;
}

static void statement(void)
{
    skip();
    if (*tp == 0 || *tp == ':')
        return;
    if (word("REM")) {
        while (*tp)
            tp++;
    } else if (word("PRINT") || accept('?')) {
        st_print();
    } else if (word("IF")) {
        num c = expr();
        if (err)
            return;
        if (!word("THEN") && !word("GOTO")) {
            error("SYNTAX");
            return;
        }
        if (c == 0) {
            while (*tp)                         /* the rest of the line is skipped */
                tp++;
            return;
        }
        skip();
        if (is_digit(*tp))
            jump((uint16_t) number());
        else
            statement();
    } else if (word("GOTO")) {
        jump((uint16_t) expr());
    } else if (word("GOSUB")) {
        uint16_t n = (uint16_t) expr();
        if (ngosub == NGOSUB) {
            error("GOSUB DEPTH");
            return;
        }
        gstk[ngosub].line = cur;
        gstk[ngosub].pos = tp;
        ngosub++;
        jump(n);
    } else if (word("RETURN")) {
        if (!ngosub) {
            error("RETURN");
            return;
        }
        ngosub--;
        cur = gstk[ngosub].line;
        tp = gstk[ngosub].pos;
    } else if (word("FOR")) {
        uint8_t v = var(), k;
        num lim, step = 1;
        expect('=');
        bas_var[v] = expr();
        if (!word("TO")) {
            error("SYNTAX");
            return;
        }
        lim = expr();
        if (word("STEP"))
            step = expr();
        if (err)
            return;
        for (k = 0; k < nfor && fstk[k].v != v; k++)
            ;
        if (k == nfor) {
            if (nfor == NFOR) {
                error("FOR DEPTH");
                return;
            }
            nfor++;
        } else
            nfor = k + 1;                       /* re-entered loop: drop the inner ones */
        fstk[k].v = v;
        fstk[k].lim = lim;
        fstk[k].step = step;
        fstk[k].line = cur;
        fstk[k].pos = tp;
    } else if (word("NEXT")) {
        uint8_t k;
        num x;
        if (!nfor) {
            error("NEXT");
            return;
        }
        k = nfor - 1;
        if (!at_end()) {
            uint8_t v = var();
            while (k && fstk[k].v != v)
                k--;
            if (fstk[k].v != v) {
                error("NEXT");
                return;
            }
        }
        x = bas_var[fstk[k].v] += fstk[k].step;
        if (fstk[k].step >= 0 ? x <= fstk[k].lim : x >= fstk[k].lim) {
            nfor = k + 1;
            cur = fstk[k].line;
            tp = fstk[k].pos;
        } else
            nfor = k;
    } else if (word("INPUT")) {
        const char *prompt = "?";
        uint8_t v;
        skip();
        if (*tp == '"') {
            uint8_t k = 0;
            tp++;
            while (*tp && *tp != '"' && k < sizeof nbuf - 1)
                nbuf[k++] = *tp++;
            nbuf[k] = 0;
            if (*tp == '"')
                tp++;
            accept(';');
            prompt = nbuf;
        }
        do {
            const char *save = tp;
            v = var();
            if (err)
                return;
            if (ui_input(ibuf, sizeof ibuf - 1, prompt) < 0) {
                error("BREAK");
                return;
            }
            tp = ibuf;
            bas_var[v] = expr();
            tp = save;
            v = var();
        } while (!err && accept(','));
    } else if (word("END") || word("STOP")) {
        running = 0;
    } else if (word("CLS")) {
        ui_cls();
    } else if (word("RUN")) {
        st_run();
    } else if (word("LIST")) {
        st_list();
    } else if (word("NEW")) {
        prog_len = 0;
        bas_nlines = 0;
        running = 0;
    } else if (word("DEG")) {
        bas_deg = 1;
        ui_mode();
    } else if (word("RAD")) {
        bas_deg = 0;
        ui_mode();
    } else if (word("LCD")) {
        bas_lcd = 1;
        ui_mode();
    } else if (word("PLAIN")) {
        bas_lcd = 0;
        ui_mode();
    } else {
        uint8_t v;
        word("LET");
        v = var();
        expect('=');
        if (!err)
            bas_var[v] = expr();
    }
}

/* ---- the entry point ------------------------------------------------------------------------------- */
static uint8_t is_statement(void)
{
    static const char *const kw[] = { "REM", "PRINT", "IF", "GOTO", "GOSUB", "RETURN", "FOR", "NEXT", "INPUT",
                                       "END", "STOP", "CLS", "RUN", "LIST", "NEW", "DEG", "RAD", "LCD", "PLAIN",
                                       "LET", 0 };
    const char *save = tp;
    uint8_t i;
    if (*tp == '?')
        return 1;
    for (i = 0; kw[i]; i++)
        if (word(kw[i])) {
            tp = save;
            return 1;
        }
    if (is_alpha(*tp) && !is_alpha(tp[1])) {        /* A=... */
        tp++;
        skip();
        if (*tp == '=') {
            tp = save;
            return 1;
        }
    }
    tp = save;
    return 0;
}

void bas_init(void)
{
    prog_len = 0;
    bas_nlines = 0;
}

/* `10 PRINT ...` is a program line, `1+2*3`, `2E3` and `5` are calculations: a program line is an integer
 * followed by a statement (a letter, not an exponent); an integer alone deletes that line if it exists */
static uint8_t is_progline(void)
{
    const char *p = tp;
    uint16_t n = 0;
    if (!is_digit(*p))
        return 0;
    while (is_digit(*p))
        n = n * 10 + (*p++ - '0');
    if (*p == 'E' && (is_digit(p[1]) || p[1] == '-' || p[1] == '+'))
        return 0;
    while (*p == ' ')
        p++;
    if (!*p) {
        uint8_t *r = lfind(n);
        return r < lend() && lnum(r) == n;
    }
    return is_alpha(*p);
}

void bas_line(char *line)
{
    char *s, q = 0;
    for (s = line; *s; s++) {                       /* upper case outside strings */
        if (*s == '"')
            q = !q;
        else if (!q && *s >= 'a' && *s <= 'z')
            *s -= 32;
    }
    err = 0;
    tp = line;
    skip();
    if (!*tp)
        return;
    if (is_progline()) {
        uint16_t n = 0;
        while (is_digit(*tp))
            n = n * 10 + (*tp++ - '0');
        skip();
        lstore(n, tp);
    } else if (is_statement()) {
        cur = 0;
        nfor = ngosub = 0;
        jumped = 0;
        run_loop();
    } else {
        num v = expr();
        skip();
        if (!err && *tp)
            error("SYNTAX");
        if (!err) {
            bas_ans = v;
            bas_fmt(v, nbuf);
            ui_result(nbuf);
        }
    }
    if (err)
        ui_error(err);
}
