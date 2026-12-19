#pragma codeseg BANK1
#include "t_bank.h"
int b1 (int x) __banked { fn_t f = b2; return f (x) + CBL; }
