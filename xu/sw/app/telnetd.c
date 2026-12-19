/* telnetd.c -- one telnet session on port 23 (raw API, runs in the tcpip thread).  On connect the server
 * sends IAC WILL ECHO, IAC WILL SGA (character mode: the client sends every key, the calculator echoes) and
 * asks the calculator to redraw.  Input bytes (IAC sequences removed, CR NUL / CR LF -> CR) go to the
 * terminal queue; output from the calculator task goes through a ring buffer that the tcpip thread drains
 * (tcpip_try_callback), so the calculator never calls lwIP directly. */
#include "lwip/tcp.h"
#include "lwip/tcpip.h"
#include "FreeRTOS.h"
#include "task.h"
#include "con.h"
#include "telnetd.h"

#define RING 1024
static uint8_t ring[RING];
static volatile uint16_t rhead, rtail;            /* head: written by the calculator, tail: by tcpip */
static volatile uint8_t kick_pending;
static struct tcp_pcb *sess;
static uint8_t iac, last_cr;

extern void calc_redraw(void);

static void drain(void *arg)
{
    (void) arg;
    kick_pending = 0;
    if (!sess)
        return;
    while (rtail != rhead) {
        uint16_t n = (rhead > rtail ? rhead : RING) - rtail;
        uint16_t room = tcp_sndbuf(sess);
        if (!room)
            break;
        if (n > room)
            n = room;
        if (tcp_write(sess, ring + rtail, n, TCP_WRITE_FLAG_COPY) != ERR_OK)
            break;
        rtail = (rtail + n) % RING;
    }
    tcp_output(sess);
}

static uint16_t ring_tail(void)                   /* 16-bit indices: not atomic on this machine */
{
    uint16_t t;
    taskENTER_CRITICAL();
    t = rtail;
    taskEXIT_CRITICAL();
    return t;
}

/* hand what is in the ring to tcpip: before the calculator waits for a key, and at half full in sink().
 * Not per write: a redraw is ~100 small writes, and each would be a TCP segment of its own. */
static void flush(void)
{
    if (sess && !kick_pending && ring_tail() != rhead) {
        kick_pending = 1;
        if (tcpip_try_callback(drain, NULL) != ERR_OK)
            kick_pending = 0;
    }
}

static void sink(const char *s, uint16_t n)
{
    while (n && sess) {
        uint16_t next = (rhead + 1) % RING;
        if (next == ring_tail()) {                 /* full: let tcpip drain */
            flush();
            vTaskDelay(1);
            continue;
        }
        ring[rhead] = (uint8_t) *s++;
        taskENTER_CRITICAL();
        rhead = next;
        taskEXIT_CRITICAL();
        n--;
    }
    if ((rhead - ring_tail()) % RING >= RING / 2)
        flush();
}

static void close_sess(struct tcp_pcb *pcb)
{
    tcp_arg(pcb, NULL);
    tcp_recv(pcb, NULL);
    tcp_sent(pcb, NULL);
    tcp_err(pcb, NULL);
    if (pcb == sess) {
        sess = NULL;
        term_net_sink = NULL;
        term_net_flush = NULL;
        calc_redraw();                             /* the calculator is back on the UART */
    }
    tcp_close(pcb);
}

static err_t on_sent(void *arg, struct tcp_pcb *pcb, u16_t len)
{
    (void) arg; (void) pcb; (void) len;
    drain(NULL);
    return ERR_OK;
}

static err_t on_recv(void *arg, struct tcp_pcb *pcb, struct pbuf *p, err_t e)
{
    struct pbuf *q;
    (void) arg; (void) e;
    if (!p) {
        close_sess(pcb);
        return ERR_OK;
    }
    for (q = p; q; q = q->next) {
        const uint8_t *b = q->payload;
        uint16_t i;
        for (i = 0; i < q->len; i++) {
            uint8_t c = b[i];
            if (iac) {                             /* IAC cmd [opt]: skip */
                if (iac == 1 && c == 255) { term_rx((char) 255); iac = 0; }
                else if (iac == 1 && c >= 251 && c <= 254) iac = 2;
                else if (iac == 1 && c == 250) iac = 3;          /* SB ... IAC SE */
                else if (iac == 3) { if (c == 255) iac = 4; }
                else if (iac == 4) iac = c == 240 ? 0 : 3;
                else iac = 0;
                continue;
            }
            if (c == 255) { iac = 1; continue; }
            if (last_cr && (c == 0 || c == '\n')) { last_cr = 0; continue; }
            last_cr = c == '\r';
            term_rx((char) c);
        }
    }
    tcp_recved(pcb, p->tot_len);
    pbuf_free(p);
    return ERR_OK;
}

static void on_err(void *arg, err_t e)
{
    (void) arg; (void) e;
    sess = NULL;
    term_net_sink = NULL;
    term_net_flush = NULL;
    calc_redraw();
}

static err_t on_accept(void *arg, struct tcp_pcb *pcb, err_t e)
{
    static const uint8_t neg[] = { 255, 251, 1, 255, 251, 3, 255, 254, 34 };  /* WILL ECHO, WILL SGA, DONT LINEMODE */
    (void) arg; (void) e;
    if (sess)                                      /* one session: the newest wins */
        close_sess(sess);
    sess = pcb;
    iac = last_cr = 0;
    rhead = rtail = 0;
    tcp_recv(pcb, on_recv);
    tcp_sent(pcb, on_sent);
    tcp_err(pcb, on_err);
    tcp_write(pcb, neg, sizeof neg, TCP_WRITE_FLAG_COPY);
    tcp_output(pcb);
    term_net_sink = sink;
    term_net_flush = flush;
    con_printf("telnet: session from %u.%u.%u.%u\n", ip4_addr1(&pcb->remote_ip), ip4_addr2(&pcb->remote_ip),
               ip4_addr3(&pcb->remote_ip), ip4_addr4(&pcb->remote_ip));
    calc_redraw();
    return ERR_OK;
}

void telnetd_init(void)                            /* in the tcpip thread */
{
    struct tcp_pcb *l = tcp_new();
    tcp_bind(l, IP_ADDR_ANY, 23);
    l = tcp_listen(l);
    tcp_accept(l, on_accept);
}
