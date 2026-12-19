/* Code banking (abi T5): __banked functions in BANK1..BANK3 (t_bank_[123].c,
   window 8000h-FFFFh, linked at n*10000h + 8000h), a call chain bank 1 -> 2 ->
   3 -> common, a recursion that crosses banks, function pointers {addr16, bank8}
   to banked and common functions, CBL restored after every return. */
#include "t_bank.h"
int common_add (int a, int b) { return a + b; }
fn_t tab[3] = { b2, b3, 0 };
int sq (int x) { return x * x; }
void main (void)
{
  CHECK (b1 (5) == 1 + 2000 + 6 + 300);
  CHECK (CBL == 0);
  CHECK (b2rec (10) == 5 * 2 + 5 * 3);
  tab[2] = sq;
  CHECK (tab[0] (1) == 2000 + 2 + 300 && tab[1] (7) == 307 && tab[2] (9) == 81);
  CHECK (CBL == 0);
  DONE ();
}
