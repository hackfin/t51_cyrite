#pragma codeseg BANK3
#include "t_bank.h"
int b3 (int x) __banked { return common_add (x, CBL * 100); }
int b3rec (int n) __banked { return n <= 0 ? 0 : 3 + b2rec (n - 1); }
