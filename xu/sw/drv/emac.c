/* emac.c -- EMAC registers and DMA descriptors (emac.h).  Same programming sequence as
 * communication/eth/driver/freertos/emac_drv.c (stmmac dwmac4 order), one channel, normal descriptors,
 * one buffer per frame; every access goes through xu_rd32 / xu_wr32 (devices are not in the linear space). */
#include "t51xu.h"
#include "emac.h"

/* LAYOUT 1 (toolchain/doc/abi-t51.md): the plain Synopsys spacing, DMA channel 0 at 0x1100 */
#define MAC_CONFIGURATION            0x0000
#define MAC_PACKET_FILTER            0x0008
#define MAC_ADDRESS0_HIGH            0x0300
#define MAC_ADDRESS0_LOW             0x0304
#define DMA_MODE                     0x1000
#define DMA_CH_CONTROL               0x1100
#define DMA_CH_TX_CONTROL            0x1104
#define DMA_CH_RX_CONTROL            0x1108
#define DMA_CH_TXDESC_LIST_ADDRESS   0x1114
#define DMA_CH_RXDESC_LIST_ADDRESS   0x111C
#define DMA_CH_TXDESC_TAIL_POINTER   0x1120
#define DMA_CH_RXDESC_TAIL_POINTER   0x1128
#define DMA_CH_TXDESC_RING_LENGTH    0x112C
#define DMA_CH_RX_CONTROL2           0x1130
#define DMA_CH_INTERRUPT_ENABLE      0x1134
#define DMA_CH_STATUS                0x1160

#define MAC_CFG_RE   (1ul << 0)
#define MAC_CFG_TE   (1ul << 1)
#define MAC_CFG_ACS  (1ul << 20)
#define MAC_CFG_CST  (1ul << 21)
#define DMA_ST_TI    (1ul << 0)
#define DMA_ST_RI    (1ul << 6)
#define DMA_ST_RBU   (1ul << 7)
#define DMA_ST_NIS   (1ul << 15)
#define TDES2_IOC    (1ul << 31)
#define TDES3_OWN    (1ul << 31)
#define TDES3_FD     (1ul << 29)
#define TDES3_LD     (1ul << 28)
#define RDES3_OWN    (1ul << 31)
#define RDES3_IOC    (1ul << 30)
#define RDES3_FD     (1ul << 29)
#define RDES3_LD     (1ul << 28)
#define RDES3_BUF1V  (1ul << 24)

/* DMA area layout (physical, uncached): TX ring, RX ring, TX buffers, RX buffers */
#define TXR          (EMAC_DMA_PHYS)
#define RXR          (EMAC_DMA_PHYS + 16 * EMAC_NTX)
#define TXB(k)       (EMAC_DMA_PHYS + 0x400 + (uint32_t) (k) * EMAC_BUF)
#define RXB(k)       (EMAC_DMA_PHYS + 0x400 + (uint32_t) (EMAC_NTX + (k)) * EMAC_BUF)
#define DESC(r, k, w) ((r) + ((uint16_t) (k) << 4) + 4 * (w))

#define R(off)       (EMAC_BASE + (off))

struct emac_stats emac_stats;
static uint8_t tnext, tdone, rnext;

static void rx_give(uint8_t k)
{
    xu_wr32(DESC(RXR, k, 0), RXB(k));
    xu_wr32(DESC(RXR, k, 1), 0);
    xu_wr32(DESC(RXR, k, 2), 0);
    xu_wr32(DESC(RXR, k, 3), RDES3_OWN | RDES3_IOC | RDES3_BUF1V);
    xu_wr32(R(DMA_CH_RXDESC_TAIL_POINTER), DESC(RXR, k, 0));
}

int8_t emac_init(const uint8_t mac[6])
{
    uint16_t i;
    xu_wr32(R(DMA_MODE), 1);                                  /* SWR */
    for (i = 0; i < 10000 && (xu_rd32(R(DMA_MODE)) & 1); i++)
        ;
    if (xu_rd32(R(DMA_MODE)) & 1)
        return -1;
    for (i = 0; i < EMAC_NTX; i++)
        xu_wr32(DESC(TXR, i, 3), 0);
    tnext = tdone = rnext = 0;
    xu_wr32(R(DMA_CH_TXDESC_LIST_ADDRESS), TXR);
    xu_wr32(R(DMA_CH_TXDESC_RING_LENGTH), EMAC_NTX - 1);
    xu_wr32(R(DMA_CH_RXDESC_LIST_ADDRESS), RXR);
    xu_wr32(R(DMA_CH_RX_CONTROL2), EMAC_NRX - 1);
    for (i = 0; i < EMAC_NRX; i++)
        rx_give((uint8_t) i);
    xu_wr32(R(MAC_ADDRESS0_HIGH), 0x80000000ul | mac[4] | (uint16_t) mac[5] << 8);
    xu_wr32(R(MAC_ADDRESS0_LOW), mac[0] | (uint16_t) mac[1] << 8 | (uint32_t) mac[2] << 16 | (uint32_t) mac[3] << 24);
    xu_wr32(R(MAC_PACKET_FILTER), 0);                         /* perfect DA filter, broadcast passes */
    xu_wr32(R(DMA_CH_INTERRUPT_ENABLE), DMA_ST_NIS | DMA_ST_RI);
    xu_wr32(R(MAC_CONFIGURATION), MAC_CFG_CST | MAC_CFG_ACS | MAC_CFG_TE | MAC_CFG_RE);
    xu_wr32(R(DMA_CH_RX_CONTROL), 1 | (uint32_t) EMAC_BUF << 1);  /* SR, RBSZ */
    xu_wr32(R(DMA_CH_TX_CONTROL), 1);                         /* ST */
    return 0;
}

uint32_t emac_tx_buf(void)
{
    uint8_t nx;
    while (tdone != tnext && !(xu_rd32(DESC(TXR, tdone, 3)) & TDES3_OWN)) {
        tdone = (tdone + 1) % EMAC_NTX;
        emac_stats.tx++;
    }
    nx = (tnext + 1) % EMAC_NTX;
    if (nx == tdone) {
        emac_stats.tx_full++;
        return 0;
    }
    return TXB(tnext);
}

void emac_tx_go(uint16_t len)
{
    uint8_t k = tnext;
    xu_wr32(DESC(TXR, k, 0), TXB(k));
    xu_wr32(DESC(TXR, k, 1), 0);
    xu_wr32(DESC(TXR, k, 2), len);
    xu_wr32(DESC(TXR, k, 3), TDES3_OWN | TDES3_FD | TDES3_LD | len);
    tnext = (k + 1) % EMAC_NTX;
    xu_wr32(R(DMA_CH_TXDESC_TAIL_POINTER), DESC(TXR, tnext, 0));   /* doorbell */
}

int16_t emac_rx_peek(uint32_t *phys)
{
    for (;;) {
        uint32_t d3 = xu_rd32(DESC(RXR, rnext, 3));
        if (d3 & RDES3_OWN)
            return -1;
        if ((d3 & (RDES3_FD | RDES3_LD)) == (RDES3_FD | RDES3_LD)) {
            *phys = RXB(rnext);
            emac_stats.rx++;
            return (int16_t) (d3 & 0x7fff);
        }
        emac_stats.rx_bad++;
        emac_rx_done();
    }
}

void emac_rx_done(void)
{
    uint8_t k = rnext;
    rnext = (rnext + 1) % EMAC_NRX;
    rx_give(k);
}

uint8_t emac_irq_ack(void)
{
    uint32_t st = xu_rd32(R(DMA_CH_STATUS));
    if (st & DMA_ST_RBU)
        emac_stats.rbu++;
    xu_wr32(R(DMA_CH_STATUS), st);                           /* write ones to clear */
    return (st & DMA_ST_RI) != 0;
}
