#include <stdint.h>
#ifdef __SDCC
__sfr __at(0x99) OUT; __sfr __at(0xFE) XEXIT;
static void pc(char c){ OUT=c; }
#define N(x) const char x[]
#else
#include <stdio.h>
static void pc(char c){ putchar(c); }
#endif
static void hx(const char *n, uint32_t v){ int8_t i; while(*n) pc(*n++); pc(' '); for(i=28;i>=0;i-=4){ uint8_t d=(uint8_t)(v>>i)&15; pc(d<10?'0'+d:'a'+d-10);} pc('\n'); }
static volatile uint32_t V=0x80fedc98ul; static volatile uint8_t i2=2; uint32_t A[4]; volatile uint16_t Z=0x1234;
uint32_t g(void){ return V; }  uint16_t g16(void){ return Z; }
void p32(uint32_t *p){ (void)p; }
uint32_t id(uint32_t a, uint32_t b){ return a+b; }
uint32_t n1(void){ return -g(); }
uint32_t n2(void){ return ~g(); }
uint32_t n3(void){ return id(g(), 0x100ul); }
uint32_t n4(void){ return id(5, g()); }
uint8_t  n5(void){ return g() ? 1 : 0; }
void m1(void){ A[i2&3] = 2 - g(); }
void m2(void){ A[i2&3] = ~g(); }
void m3(void){ A[i2&3] = g() - g(); }
void m4(uint32_t v){ A[i2&3] = v + g(); }
void m5(uint32_t v){ A[i2&3] = v | g(); }
uint32_t s3(uint32_t a, uint32_t b){ uint32_t d=a+b, e=a-d; p32(&a); return d^e; }
uint32_t s7(uint32_t a, uint32_t b, uint32_t c){ uint32_t x=a^b, y=b^c, r; p32(&x); p32(&y); r = x - g(); p32(&r); return r^y; }
uint32_t z1(uint8_t a){ return (uint32_t)a - (uint32_t)a; }
uint32_t z2(uint32_t a){ return a ^ a; }
uint8_t b1(uint16_t v){ return (uint8_t)((uint8_t)((uint8_t)v << 6) >> 2); }
uint8_t b2(uint32_t v){ return (uint8_t)((uint8_t)2 - (uint8_t)v); }
uint8_t b3(uint16_t v){ return (uint8_t)((uint8_t)0 - (uint8_t)v); }
uint16_t t1(uint16_t a, uint16_t b){ uint8_t c=(uint8_t)(a+111); return (int16_t)(uint16_t)c < (int16_t)b ? b : g16(); }
#define SW(x) ((uint16_t)((((x) & 0x00ffU) << 8) | (((x) & 0xff00U) >> 8)))
uint32_t c16(uint8_t ttl, uint8_t proto, const uint32_t *a, uint16_t len){ uint32_t c=0; /* #16: lwIP ip4.c, the inline IP header checksum */
  c += SW(proto | (ttl << 8)); c += a[0] & 0xFFFF; c += a[0] >> 16; c += SW(0 | (0x45 << 8)); c += SW(len); c += a[1] & 0xFFFF; c += a[1] >> 16;
  c = (c >> 16) + (c & 0xFFFF); c = (c >> 16) + c; c = ~c; return c & 0xFFFF; }
static const uint32_t ip[] = { 0x014da8c0ul, 0x334da8c0ul, 0xfffffffful, 0 };
static const char *const tab[] = { "abc", "xyz", 0 };
int main_(void)
{
  hx("6_neg",n1()); hx("10_cpl",n2()); hx("5b_f(g(),c)",n3()); hx("5a_f(c,g())",n4()); V=0x80000000ul; hx("8_if(g())",n5()); V=0x80fedc98ul;
  m1(); hx("10_c-g()->mem",A[2]); m2(); hx("10_~g()->mem",A[2]); m3(); hx("10_g()-g()",A[2]); m4(0x01020304ul); hx("10_v+g()->mem",A[2]); m5(0x01020304ul); hx("10_v|g()->mem",A[2]);
  hx("3_bp",s3(0x11223344ul,0x01010101ul)); hx("7_x-g()",s7(0x11223344ul,0x01010101ul,7)); hx("11_x-x",z1(5)); hx("11_x^x",z2(0x12345678ul));
  hx("12_u8<<6>>2",b1(0x1f3)); hx("13_2-u8",b2(0x1234)); hx("13_0-u8",b3(0x1234)); hx("14_tern",t1(5,3)); hx("14_tern2",t1(5,0x300)); hx("9_tab",((uint32_t)(uint8_t)tab[i2-1][0]<<8)|(uint8_t)tab[0][2]);
  hx("16_chksum",c16(255,6,ip,0x2c)); hx("16_chksum",c16(255,17,ip+2,0x150)); hx("16_ttl",SW(6 | ((uint8_t)255 << 8)));
  return 0;
}
#ifdef __SDCC
void main(void){ main_(); XEXIT=0; for(;;); }
#else
int main(void){ return main_(); }
#endif
