#pragma codeseg BANK2
#include "t_bank.h"
int b2 (int x) __banked { return b3 (x + 1) + CBL * 1000; }
int b2rec (int n) __banked { return n <= 0 ? 0 : 2 + b3rec (n - 1); }
