/* Wrong code fixed in patch 0007; numbers as in sw/COMPILER_ISSUES.md, letters: found by toolcheck/ccfuzz.py and
   SDCC's regression suite.  Every check compares with a value computed by hand or with a volatile reference. */
#include <setjmp.h>
#include <stdlib.h>
#include <string.h>
#include "t51test.h"
typedef struct { uint8_t a; uint32_t b; uint16_t c; } T;
typedef struct { uint8_t x[300]; } B;
typedef struct { uint8_t f3 : 3, f5 : 5; uint16_t w; } F;
volatile uint32_t V = 0x80fedc98ul;
volatile uint16_t Z = 0x1234;
volatile uint8_t i2 = 2, n5 = 5, n200 = 200;
volatile uint64_t Q = 0x9123456789abcdefull;
uint32_t A[4];
F GF[4];
B big;
uint32_t g (void) { return V; }
uint16_t g16 (void) { return Z; }
uint64_t g64 (uint64_t x) { return x + 0x0102030405060708ull; }
void p32 (uint32_t *p) { (void) p; }
void p8 (uint8_t *p) { (void) p; }
uint32_t id (uint32_t a, uint32_t b) { return a + b; }
uint32_t spill3 (uint32_t a, uint32_t b) { uint32_t d = a + b, e = a - d; p32 (&a); return d ^ e; }                      /* #3 */
uint16_t spillcall (uint16_t a, uint16_t b, uint8_t n) { uint16_t r = g16 (); uint8_t k = n; p8 (&k); while (n--) r += a ^ (b << k); return r; }  /* #4 */
uint32_t neg (void) { return -g (); }                                                                                     /* #6 */
uint32_t cpl (void) { return ~g (); }                                                                                     /* #10 */
uint32_t late (uint32_t x) { uint32_t y = x; p32 (&y); return (g () - y) >> 9; }                                          /* #7, #15 */
uint8_t truth (void) { return g () ? 1 : 0; }                                                                             /* #8 */
static const char *const tab[] = { "abc", "xyz", 0 };                                                                     /* #9 */
uint32_t zero (uint8_t a) { return (uint32_t) a - (uint32_t) a; }                                                         /* #11 */
uint8_t ushift (uint16_t v) { return (uint8_t) ((uint8_t) ((uint8_t) v << 6) >> 2); }                                     /* #12 */
uint8_t loopuse (uint16_t v0, uint8_t v1, uint8_t v2)                                                                     /* #13 */
{
  uint16_t v3 = (uint16_t) (v0 + 111);
  uint32_t v4 = (uint32_t) (v1 + 148);
  uint8_t i;
  for (i = 0; i < 4; i++) v2 = (uint8_t) (v2 + v1);
  p8 (&v2);
  return (uint8_t) ((uint8_t) v4 ^ (uint8_t) v3) + v2;
}
uint32_t across (uint16_t k) { uint32_t r = (uint32_t) k * k; p32 (&A[0]); return r; }                                    /* a: ruonly */
uint64_t wide (uint64_t a, uint16_t b) { uint64_t l = a; return g64 (l) >> 32 ^ b; }                                      /* b: r4..r7 */
uint32_t twolits (uint16_t v0) { int32_t k = 0xb9; return (uint32_t) (int16_t) v0 - (uint32_t) k - 0xa8a19647ul; }        /* c: float literal */
uint8_t cmpspill (uint8_t v0, uint8_t v6, uint8_t n)                                                                      /* d: carry */
{
  uint8_t f = v0 > v6, r = 0, i;
  uint32_t a = v0, b = v6, c = n, d = v0 ^ v6, e = v0 + n;
  for (i = 0; i < n; i++) { a += b; b ^= c; c += d; d -= e; e += i; if (f) r++; }
  p32 (&a);
  return r + (uint8_t) ((a ^ b ^ c ^ d ^ e) & 0);
}
uint16_t avg (uint8_t n)                                                                                                  /* e: push / pop in a loop */
{
  uint32_t sum = n / 2;
  uint8_t index = n;
  do { --index; sum += A[index & 3]; } while (index & 7);
  return (uint16_t) (sum / n);
}
uint32_t bystruct (uint16_t k, T s, uint8_t z) { s.b += k; return s.a + s.b + s.c + z; }                                  /* f: struct parameter */
uint16_t bybig (B s, uint8_t z) { uint16_t i, r = z; for (i = 0; i < 300; i++) r += s.x[i]; return r; }
#define SW(x) ((uint16_t) ((((x) & 0x00ffU) << 8) | (((x) & 0xff00U) >> 8)))
uint32_t ttl (uint8_t t, uint8_t p) { uint32_t c = 0x11; c += SW (p | (t << 8)); return c; }                              /* #16 */
uint32_t mask32 (int32_t x) { return (x & 0xff000000ul) >> 8; }
uint8_t cmp24 (uint8_t i, uint8_t a, uint8_t b) { return (uint8_t) (((int32_t) GF[i & 3].w - 0x8000l != 1) ? a : b); }    /* m: peephole 241 */
uint8_t shl16 (uint32_t a, uint16_t b) { return (uint8_t) (a - ((uint32_t) b << 16)); }                                    /* o: compiler crash */
uint8_t bfcmp (uint8_t i, uint8_t c) { return (GF[i].f3 > c) | (GF[i].f3 < c) << 1 | (GF[i].f5 >= c) << 2; }                 /* p: s.f3 > c was a signed compare */
jmp_buf jb;
void jump (uint8_t n) { uint32_t l = n; p32 (&l); if (n) jump (n - 1); else longjmp (jb, 7); }
void main (void)
{
  T t = { 1, 0x23456789ul, 0xabcd };
  uint16_t i, r;
  int j;
  void *m;
  CHECK (id (g (), 0x100ul) == 0x80fedd98ul);                                                                             /* #5 */
  CHECK (id (5, g ()) == 0x80fedc9dul);
  CHECK (spill3 (0x11223344ul, 0x01010101ul) == 0xecddcabaul);
  CHECK (spillcall (0x1111, 3, n5) == (uint16_t) (0x1234 + 5 * (0x1111 ^ 0x60)));
  CHECK (neg () == 0x7f012368ul);
  CHECK (cpl () == 0x7f012367ul);
  CHECK (late (0x11ul) == 0x00407f6eul);
  V = 0x80000000ul; CHECK (truth () == 1); V = 0; CHECK (truth () == 0); V = 0x80fedc98ul;
  CHECK (tab[i2 - 1][0] == 'x' && tab[0][2] == 'c' && !tab[2]);
  CHECK (zero (5) == 0);
  CHECK (ushift (0x1f3) == 0x30);
  CHECK (loopuse (100, n5, 1) == (uint8_t) ((153 ^ 211) + 21));
  CHECK (across (0xfffe) == 0xfffc0004ul);
  CHECK (wide (Q, 1) == 0x9225486aull);
  CHECK (twolits (654) == 0x575e6b8eul);
  CHECK (cmpspill (0x85, 0x33, 4) == 4 && cmpspill (0x33, 0x85, 4) == 0);
  for (i = 0; i < 4; i++) A[i] = 100 * i;
  CHECK (avg (8) == 150);
  CHECK (bystruct (3, t, 4) == 1 + 0x23456789ul + 3 + 0xabcd + 4);
  for (i = 0, r = 9; i < 300; i++) { big.x[i] = i * 7; r += (uint8_t) (i * 7); }
  CHECK (bybig (big, 9) == r);
  GF[1].w = 0xa5f3; GF[2].f3 = 5; GF[2].f5 = 0;                                                                           /* g: bit-fields */
  GF[i2].f5 = (uint8_t) ((uint8_t) ((uint8_t) GF[i2 - 1].w + (uint8_t) 0x5b) & n200) & 31;
  CHECK (GF[2].f5 == ((((0xf3 + 0x5b) & 0xff) & 200) & 31) && GF[2].f3 == 5);
  CHECK ((n5 <= n200) == 1 && (n200 <= n5) != 1);                                                                         /* h: SDCC bug 3355 */
  CHECK (Q % 0xfffffffffffffff5ull == 0x9123456789abcdefull && Q / 0x100000010ull == 0x9123455eull);                      /* i: "power of 2" */
  CHECK (Q >> 60 == 9 && (Q & 0xffff) == 0xcdef);
  CHECK (ttl (255, 6) == 0x710 && ttl (64, 17) == 0x1151);                                                                /* #16 */
  CHECK (mask32 (-2147483647l) == 0x00800000ul);
  GF[3].w = 0x7f85; CHECK (cmp24 (3, 7, 9) == 7); GF[3].w = 0x8001; CHECK (cmp24 (3, 7, 9) == 9);
  { uint64_t one = 1, m = 0xffffffff5b490e07ull; int64_t d = -5; CHECK ((one & m) == 1 && m != (one | m << 1) && d / 2 == -2); }   /* n */
  CHECK (shl16 (0x12345678ul, Z) == 0x78);
  CHECK (bfcmp (2, n200) == 2 && bfcmp (2, 1) == 5);
  { uint32_t y = V; uint64_t k = (Q ^ Q) | 0x729c7cce63748887ull; CHECK ((uint16_t) (k << 45) == 0 && (uint8_t) ((y ^ y | 0x89abcdeful) << 8) == 0); }   /* q */
  j = setjmp (jb);                                                                                                        /* k: setjmp */
  if (!j) jump (3);
  CHECK (j == 7);
  m = malloc (100); CHECK (m != 0); memset (m, 0x5a, 100); CHECK (((uint8_t *) m)[99] == 0x5a); free (m);                 /* l: malloc */
  DONE ();
}
