/* lwipopts.h -- lwIP for the powerdrive T51 (sdcc -mt51): NO_SYS = 0 with the RAW API.
 *
 * Why raw API and not netconn: the only application is one telnet session.  Its callbacks run in the
 * tcpip thread and hand characters to the calculator task through a FreeRTOS queue; output goes back
 * through tcpip_try_callback.  netconn would add api_lib + api_msg (~20 KB of T51 code) and one message
 * round trip (two context switches, each copying the IRAM stack) per write, for nothing we need.
 * NO_SYS = 0 is kept so that the timeouts, DHCP and TCP timers run in their own thread (tcpip.c) and
 * the EMAC RX task feeds tcpip_input; sys_arch is our own (port/lwip): contrib/ports/freertos returns a
 * struct (sys_thread_t), which SDCC cannot compile.
 *
 * Memory: everything dynamic comes from the FreeRTOS heap in DDR (MEM_CUSTOM_ALLOCATOR + MEMP_MEM_MALLOC).
 * size_t is 16 bits on -mt51. */
#ifndef LWIPOPTS_H
#define LWIPOPTS_H

#define NO_SYS                          0
#define SYS_LIGHTWEIGHT_PROT            1
#define LWIP_TCPIP_CORE_LOCKING         0
#define LWIP_SOCKET                     0
#define LWIP_NETCONN                    0
#define LWIP_NETIF_API                  0
#define LWIP_IPV4                       1
#define LWIP_IPV6                       0
#define LWIP_ARP                        1
#define LWIP_ICMP                       1
#define LWIP_UDP                        1
#define LWIP_TCP                        1
#define LWIP_DHCP                       1
#define LWIP_DHCP_DOES_ACD_CHECK        0
#define LWIP_ACD                        0
#define LWIP_AUTOIP                     0
#define LWIP_IGMP                       0
#define LWIP_DNS                        0
#define LWIP_RAW                        0
#define IP_REASSEMBLY                   0
#define IP_FRAG                         0
#define LWIP_STATS                      0
#define LWIP_NETIF_STATUS_CALLBACK      1
#define LWIP_NETIF_LINK_CALLBACK        0
#define LWIP_NETIF_TX_SINGLE_PBUF       0
#define LWIP_TCP_KEEPALIVE              0
#define LWIP_SINGLE_NETIF               1

/* memory: the FreeRTOS heap */
#define MEM_CUSTOM_ALLOCATOR            1
#define MEM_CUSTOM_FREE                 vPortFree
#define MEM_CUSTOM_MALLOC               pvPortMalloc
#define MEM_CUSTOM_CALLOC               lwip_t51_calloc
#define MEMP_MEM_MALLOC                 1
#define MEM_ALIGNMENT                   4
#define MEM_SIZE                        4096
#define PBUF_POOL_SIZE                  8
#define PBUF_POOL_BUFSIZE               640
#define MEMP_NUM_PBUF                   8
#define MEMP_NUM_TCP_PCB                2
#define MEMP_NUM_TCP_PCB_LISTEN         1
#define MEMP_NUM_TCP_SEG                8
#define MEMP_NUM_UDP_PCB                2
#define MEMP_NUM_SYS_TIMEOUT            (LWIP_NUM_SYS_TIMEOUT_INTERNAL + 1)
#define TCP_MSS                         536
#define TCP_WND                         (2 * TCP_MSS)
#define TCP_SND_BUF                     (2 * TCP_MSS)
#define TCP_SND_QUEUELEN                8
#define LWIP_WND_SCALE                  0

/* software checksums (the MAC's CIC offload is an option, emac.c) */
#define CHECKSUM_GEN_IP                 1
#define CHECKSUM_GEN_UDP                1
#define CHECKSUM_GEN_TCP                1
#define CHECKSUM_GEN_ICMP               1
#define LWIP_CHKSUM_ALGORITHM           2

/* threads (stack sizes in bytes: StackType_t is a byte) */
#define TCPIP_THREAD_NAME               "tcpip"
#define TCPIP_THREAD_STACKSIZE          1536
#define TCPIP_THREAD_PRIO               3
#define TCPIP_MBOX_SIZE                 8
#define DEFAULT_THREAD_STACKSIZE        768
#define DEFAULT_RAW_RECVMBOX_SIZE       4
#define DEFAULT_UDP_RECVMBOX_SIZE       4
#define DEFAULT_TCP_RECVMBOX_SIZE       4
#define DEFAULT_ACCEPTMBOX_SIZE         2

#define LWIP_DEBUG                      0
#define LWIP_NOASSERT                   1
#define LWIP_PROVIDE_ERRNO              1
#define LWIP_TIMEVAL_PRIVATE            0

#include <stddef.h>
void *lwip_t51_calloc(size_t n, size_t sz);
void *pvPortMalloc(size_t n);
void vPortFree(void *p);
#endif
