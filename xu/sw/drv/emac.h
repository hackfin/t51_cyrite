/* emac.h -- the l8 EMAC (DWC Ether QoS subset, emac_regs (not included)) for the T51.
 * ALL register and descriptor access of the EMAC is in emac.c.  Rings and buffers sit in the uncached DDR
 * alias (EMAC_DMA_PHYS) and are reached through the XU data channel, so no cache maintenance is needed. */
#ifndef EMAC_H
#define EMAC_H
#include <stdint.h>

#define EMAC_NRX   8
#define EMAC_NTX   4
#define EMAC_BUF   1536

struct emac_stats { uint16_t rx, tx, rx_bad, tx_full, rbu; };
extern struct emac_stats emac_stats;

int8_t   emac_init(const uint8_t mac[6]);
uint32_t emac_tx_buf(void);                 /* physical buffer of the next TX slot, 0 = ring full */
void     emac_tx_go(uint16_t len);          /* hand that slot to the DMA */
int16_t  emac_rx_peek(uint32_t *phys);      /* length of the next received frame and its buffer, -1 none */
void     emac_rx_done(void);
uint8_t  emac_irq_ack(void);                /* status read and cleared; 1 = RX event */
#endif
