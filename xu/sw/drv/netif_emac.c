/* netif_emac.c -- the EMAC as an lwIP netif (NO_SYS = 0).  RX: the EMAC interrupt wakes the "erx" task, which
 * copies each frame from the uncached ring buffer into a pool pbuf and hands it to tcpip_input.  TX: the pbuf
 * chain is copied into the next TX ring buffer in the tcpip thread. */
#include "lwip/opt.h"
#include "lwip/pbuf.h"
#include "lwip/tcpip.h"
#include "lwip/etharp.h"
#include "netif/ethernet.h"
#include "FreeRTOS.h"
#include "task.h"
#include "t51xu.h"
#include "emac.h"
#include "netif_emac.h"

static TaskHandle_t xRx;
static struct netif *rx_nif;

static err_t emacif_output(struct netif *nif, struct pbuf *p)
{
    uint32_t b;
    uint16_t off = 0;
    uint16_t tries = 0;
    (void) nif;
    while ((b = emac_tx_buf()) == 0) {
        if (++tries > 200)
            return ERR_MEM;
        vTaskDelay(1);
    }
    for (; p; p = p->next) {
        /* word copies: a pbuf boundary not on 4 bytes goes through a small bounce */
        if ((off & 3) == 0) {
            xu_copy_out(b + off, p->payload, p->len);
        } else {
            uint16_t i;
            const uint8_t *s = p->payload;
            for (i = 0; i < p->len; i++)
                xu_wr8(b + off + i, s[i]);
        }
        off += p->len;
    }
    if (off < 60)
        off = 60;
    emac_tx_go(off);
    return ERR_OK;
}

uint8_t xPortEmacIrq(void)
{
    BaseType_t w = pdFALSE;
    if (emac_irq_ack() && xRx)
        vTaskNotifyGiveFromISR(xRx, &w);
    return w;
}

static void rx_task(void *arg)
{
    (void) arg;
    for (;;) {
        uint32_t phys;
        int16_t len;
        while ((len = emac_rx_peek(&phys)) >= 0) {
            struct pbuf *p = pbuf_alloc(PBUF_RAW, (u16_t) len, PBUF_POOL), *q;
            if (p) {
                uint16_t off = 0;
                for (q = p; q; q = q->next) {
                    xu_copy_in(q->payload, phys + off, q->len);
                    off += q->len;
                }
                if (rx_nif->input(p, rx_nif) != ERR_OK)
                    pbuf_free(p);
            }
            emac_rx_done();
        }
        ulTaskNotifyTake(pdTRUE, configTICK_RATE_HZ / 10);  /* also polls every 100 ms */
    }
}

err_t emacif_init(struct netif *nif)
{
    nif->name[0] = 'e';
    nif->name[1] = '0';
    nif->output = etharp_output;
    nif->linkoutput = emacif_output;
    nif->mtu = 1500;
    nif->hwaddr_len = 6;
    nif->flags = NETIF_FLAG_BROADCAST | NETIF_FLAG_ETHARP | NETIF_FLAG_ETHERNET | NETIF_FLAG_LINK_UP;
    if (emac_init(nif->hwaddr) < 0)
        return ERR_IF;
    rx_nif = nif;
    xTaskCreate(rx_task, "erx", 640, NULL, 3, &xRx);
    XIE |= 1 << XU_IRQ_EMAC;
    return ERR_OK;
}
