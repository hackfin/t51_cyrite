/* sys_arch.c -- lwIP OS layer on FreeRTOS (NO_SYS = 0) for sdcc -mt51; see arch/sys_arch.h. */
#include "lwip/opt.h"
#include "lwip/sys.h"
#include "lwip/err.h"

void sys_init(void) { }

u32_t sys_now(void)
{
    return xTaskGetTickCount() * portTICK_PERIOD_MS;
}

sys_prot_t sys_arch_protect(void)
{
    taskENTER_CRITICAL();
    return 0;
}

void sys_arch_unprotect(sys_prot_t pval)
{
    (void) pval;
    taskEXIT_CRITICAL();
}

void sys_arch_msleep(u32_t ms)
{
    vTaskDelay(ms / portTICK_PERIOD_MS);
}

err_t sys_sem_new(sys_sem_t *sem, u8_t count)
{
    *sem = xSemaphoreCreateBinary();
    if (!*sem)
        return ERR_MEM;
    if (count)
        xSemaphoreGive(*sem);
    return ERR_OK;
}

void sys_sem_signal(sys_sem_t *sem) { xSemaphoreGive(*sem); }
void sys_sem_free(sys_sem_t *sem) { vSemaphoreDelete(*sem); *sem = NULL; }

static TickType_t ticks(u32_t ms)
{
    TickType_t t = ms / portTICK_PERIOD_MS;
    return t ? t : 1;
}

u32_t sys_arch_sem_wait(sys_sem_t *sem, u32_t timeout)
{
    TickType_t t0 = xTaskGetTickCount();
    if (!xSemaphoreTake(*sem, timeout ? ticks(timeout) : portMAX_DELAY))
        return SYS_ARCH_TIMEOUT;
    return (xTaskGetTickCount() - t0) * portTICK_PERIOD_MS;
}

err_t sys_mutex_new(sys_mutex_t *m)
{
    *m = xSemaphoreCreateMutex();
    return *m ? ERR_OK : ERR_MEM;
}

void sys_mutex_lock(sys_mutex_t *m) { xSemaphoreTake(*m, portMAX_DELAY); }
void sys_mutex_unlock(sys_mutex_t *m) { xSemaphoreGive(*m); }
void sys_mutex_free(sys_mutex_t *m) { vSemaphoreDelete(*m); *m = NULL; }

err_t sys_mbox_new(sys_mbox_t *mb, int size)
{
    *mb = xQueueCreate((UBaseType_t) size, sizeof(void *));
    return *mb ? ERR_OK : ERR_MEM;
}

void sys_mbox_post(sys_mbox_t *mb, void *msg)
{
    xQueueSend(*mb, &msg, portMAX_DELAY);
}

err_t sys_mbox_trypost(sys_mbox_t *mb, void *msg)
{
    return xQueueSend(*mb, &msg, 0) == pdTRUE ? ERR_OK : ERR_MEM;
}

err_t sys_mbox_trypost_fromisr(sys_mbox_t *mb, void *msg)
{
    BaseType_t w = pdFALSE;
    if (xQueueSendFromISR(*mb, &msg, &w) != pdTRUE)
        return ERR_MEM;
    portYIELD_FROM_ISR(w);
    return ERR_OK;
}

u32_t sys_arch_mbox_fetch(sys_mbox_t *mb, void **msg, u32_t timeout)
{
    void *dummy;
    TickType_t t0 = xTaskGetTickCount();
    if (!msg)
        msg = &dummy;
    if (!xQueueReceive(*mb, msg, timeout ? ticks(timeout) : portMAX_DELAY)) {
        *msg = NULL;
        return SYS_ARCH_TIMEOUT;
    }
    return (xTaskGetTickCount() - t0) * portTICK_PERIOD_MS;
}

u32_t sys_arch_mbox_tryfetch(sys_mbox_t *mb, void **msg)
{
    void *dummy;
    if (!msg)
        msg = &dummy;
    if (!xQueueReceive(*mb, msg, 0)) {
        *msg = NULL;
        return SYS_MBOX_EMPTY;
    }
    return 0;
}

void sys_mbox_free(sys_mbox_t *mb) { vQueueDelete(*mb); *mb = NULL; }

sys_thread_t sys_thread_new(const char *name, lwip_thread_fn thread, void *arg, int stacksize, int prio)
{
    TaskHandle_t h = NULL;
    xTaskCreate(thread, name, (configSTACK_DEPTH_TYPE) stacksize, arg, (UBaseType_t) prio, &h);
    return h;
}
