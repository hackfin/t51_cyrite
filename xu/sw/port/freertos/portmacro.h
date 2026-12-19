/* portmacro.h -- FreeRTOS port for the T51 in t51 mode, compiled by sdcc -mt51 (portable/SDCC/T51).
 *
 * Model: 8-bit core, 4-byte linear data pointers, reentrant code whose frames live on the EXTERNAL stack
 * {SSEG, _spx} (toolchain/doc/abi-t51.md).  A task stack is a piece of heap that grows UPWARDS; it holds the task's
 * external-stack frames and, while the task is switched out, its saved context (the IRAM stack image).
 * The IRAM stack (__start__stack .. SP) is shared: it is copied out on every switch (it only holds return
 * addresses and saved registers, typically 30-60 bytes).  Critical sections clear XIE.EA (the 8051 EA) and
 * count nesting per task. */
#ifndef PORTMACRO_H
#define PORTMACRO_H
#include <stdint.h>
#include <stddef.h>

#define portCHAR        char
#define portFLOAT       float
#define portDOUBLE      float
#define portLONG        long
#define portSHORT       short
#define portSTACK_TYPE  uint8_t
#define portBASE_TYPE   char
#define portPOINTER_SIZE_TYPE uint32_t

typedef portSTACK_TYPE StackType_t;
typedef signed char    BaseType_t;
typedef unsigned char  UBaseType_t;
typedef uint32_t       TickType_t;
#define portMAX_DELAY  ((TickType_t) 0xffffffffUL)
#define portTICK_TYPE_IS_ATOMIC 0

#define portSTACK_GROWTH      (1)
#define portBYTE_ALIGNMENT    4
#define portTICK_PERIOD_MS    ((TickType_t) 1000 / configTICK_RATE_HZ)
#define portNOP()             __asm__("nop")

/* XIE.EA = bit AFh (toolchain/doc/abi-t51.md) */
#define portDISABLE_INTERRUPTS() __asm__("clr\t0xAF")
#define portENABLE_INTERRUPTS()  __asm__("setb\t0xAF")

extern volatile __data uint8_t ucPortCritNesting;
extern void vPortEnterCritical(void);
extern void vPortExitCritical(void);
#define portENTER_CRITICAL()  vPortEnterCritical()
#define portEXIT_CRITICAL()   vPortExitCritical()

/* interrupt-safe "critical" from ISRs: the T51 runs ISRs at one level, they cannot nest */
#define portSET_INTERRUPT_MASK_FROM_ISR()       0
#define portCLEAR_INTERRUPT_MASK_FROM_ISR(x)    ((void)(x))

extern void vPortYield(void) __naked;
#define portYIELD()               vPortYield()
extern volatile __data uint8_t ucPortYieldPending;
#define portYIELD_FROM_ISR(x)     do { if (x) ucPortYieldPending = 1; } while (0)
#define portEND_SWITCHING_ISR(x)  portYIELD_FROM_ISR(x)

#define portTASK_FUNCTION_PROTO(vFunction, pvParameters) void vFunction(void *pvParameters)
#define portTASK_FUNCTION(vFunction, pvParameters)       void vFunction(void *pvParameters)

/* the interrupt entries (vectors 0003h + 8n), declared where main() is so that SDCC builds the IVT */
void vPortIrqEmac(void) __interrupt(0) __naked;
void vPortIrqTick(void) __interrupt(1) __naked;
void vPortIrqUart(void) __interrupt(4) __naked;

/* device handlers the port's dispatcher calls (in task context of the interrupted task, EA = 0);
 * they return nonzero when a task switch is wanted */
extern uint8_t xPortEmacIrq(void);
extern uint8_t xPortUartIrq(void);
#endif
