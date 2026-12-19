/* arch/sys_arch.h -- lwIP OS layer on FreeRTOS for sdcc -mt51.  Own (not contrib/ports/freertos): SDCC
 * cannot return a struct, and contrib's sys_thread_t is one; here every handle is a plain pointer. */
#ifndef LWIP_ARCH_SYS_ARCH_H
#define LWIP_ARCH_SYS_ARCH_H
#include "FreeRTOS.h"
#include "task.h"
#include "queue.h"
#include "semphr.h"

typedef SemaphoreHandle_t sys_sem_t;
typedef SemaphoreHandle_t sys_mutex_t;
typedef QueueHandle_t     sys_mbox_t;
typedef TaskHandle_t      sys_thread_t;
typedef uint8_t           sys_prot_t;

#define sys_sem_valid(s)            (*(s) != NULL)
#define sys_sem_set_invalid(s)      (*(s) = NULL)
#define sys_mutex_valid(m)          (*(m) != NULL)
#define sys_mutex_set_invalid(m)    (*(m) = NULL)
#define sys_mbox_valid(m)           (*(m) != NULL)
#define sys_mbox_set_invalid(m)     (*(m) = NULL)
#define sys_sem_valid_val(s)        ((s) != NULL)
#define sys_mbox_valid_val(m)       ((m) != NULL)
#endif
