/* arch/cc.h -- lwIP compiler / platform glue for sdcc -mt51 (little endian, 16-bit int, 4-byte pointers) */
#ifndef LWIP_ARCH_CC_H
#define LWIP_ARCH_CC_H
#include <stdint.h>
#include <stddef.h>

#define BYTE_ORDER              LITTLE_ENDIAN
#define LWIP_NO_INTTYPES_H      1
#define X8_F  "02x"
#define U16_F "u"
#define S16_F "d"
#define X16_F "x"
#define U32_F "lu"
#define S32_F "ld"
#define X32_F "lx"
#define SZT_F "u"
typedef uint32_t mem_ptr_t;
#define LWIP_NO_UNISTD_H        1
#define LWIP_NO_LIMITS_H        0
#define LWIP_NO_CTYPE_H         1
#define LWIP_RAND()             ((u32_t) lwip_t51_rand())
uint32_t lwip_t51_rand(void);

void con_printf(const char *fmt, ...);
void con_panic(const char *what, unsigned line);
#define LWIP_PLATFORM_DIAG(x)   do { con_printf x; } while (0)
#define LWIP_PLATFORM_ASSERT(x) con_panic(x, __LINE__)

#define PACK_STRUCT_BEGIN
#define PACK_STRUCT_END
#define PACK_STRUCT_STRUCT
#define PACK_STRUCT_FIELD(x)    x
#endif
