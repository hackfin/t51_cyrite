/* net.c -- network bring-up in the tcpip thread: the EMAC netif, DHCP, and after 3 s without a lease the
 * static fallback 192.168.77.51/24 (gateway .1); then the telnet server. */
#include "lwip/tcpip.h"
#include "lwip/dhcp.h"
#include "lwip/netif.h"
#include "lwip/timeouts.h"
#include "netif_emac.h"
#include "telnetd.h"
#include "con.h"
#include "FreeRTOS.h"
#include "task.h"

static struct netif nif;

static void status_cb(struct netif *n)
{
    const ip4_addr_t *a = netif_ip4_addr(n);
    if (!ip4_addr_isany(a))
        con_printf("net: %u.%u.%u.%u %s\n", ip4_addr1(a), ip4_addr2(a), ip4_addr3(a), ip4_addr4(a),
                   dhcp_supplied_address(n) ? "(dhcp)" : "(static)");
}

static void fallback(void *arg)
{
    ip4_addr_t ip, mask, gw;
    (void) arg;
    if (dhcp_supplied_address(&nif))
        return;
    dhcp_release_and_stop(&nif);
    IP4_ADDR(&ip, 192, 168, 77, 51);
    IP4_ADDR(&mask, 255, 255, 255, 0);
    IP4_ADDR(&gw, 192, 168, 77, 1);
    netif_set_addr(&nif, &ip, &mask, &gw);
}

static void net_up(void *arg)
{
    (void) arg;
    nif.hwaddr[0] = 0x02; nif.hwaddr[1] = 0x00; nif.hwaddr[2] = 0x4c;
    nif.hwaddr[3] = 0x38; nif.hwaddr[4] = 0x00; nif.hwaddr[5] = 0x51;
    if (!netif_add(&nif, NULL, NULL, NULL, NULL, emacif_init, tcpip_input)) {
        con_puts("net: no EMAC\n");
        return;
    }
    netif_set_status_callback(&nif, status_cb);
    netif_set_default(&nif);
    netif_set_up(&nif);
    dhcp_start(&nif);
    sys_timeout(3000, fallback, NULL);
    telnetd_init();
    con_puts("net: dhcp ...\n");
}

void net_init(void)
{
    tcpip_init(net_up, NULL);
}

/* lwIP platform hooks (arch/cc.h, lwipopts.h) */
static uint32_t rnd = 0x5151u;
uint32_t lwip_t51_rand(void)
{
    rnd = rnd * 1103515245ul + 12345;
    return rnd ^ xTaskGetTickCount();
}

void *lwip_t51_calloc(size_t n, size_t sz)
{
    uint16_t len = n * sz, i;
    uint8_t *p = pvPortMalloc(len);
    if (p)
        for (i = 0; i < len; i++)
            p[i] = 0;
    return p;
}
