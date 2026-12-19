/* function pointers, switch jump tables (JMP @A+DPTR with A cleared), a
   callback table in const data */
#include "t51test.h"
static int add (int a, int b) { return a + b; }
static int sub (int a, int b) { return a - b; }
static int mul (int a, int b) { return a * b; }
typedef int (*op_t) (int, int);
const op_t ops[3] = { add, sub, mul };
int apply (op_t f, int a, int b) { return f (a, b); }
int sw (uint8_t k)
{
  switch (k) {
  case 0: return 10; case 1: return 11; case 2: return 12; case 3: return 13;
  case 4: return 14; case 5: return 15; case 6: return 16; case 7: return 17;
  case 8: return 18; case 9: return 19; case 10: return 20; default: return -1;
  }
}
void main (void)
{
  uint8_t k; int s = 0;
  CHECK (apply (ops[0], 3, 4) == 7 && apply (ops[1], 3, 4) == -1 && apply (ops[2], 3, 4) == 12);
  for (k = 0; k < 12; k++) s += sw (k);
  CHECK (s == 10 + 11 + 12 + 13 + 14 + 15 + 16 + 17 + 18 + 19 + 20 - 1);
  DONE ();
}
