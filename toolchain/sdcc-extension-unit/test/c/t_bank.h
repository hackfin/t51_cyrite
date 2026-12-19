#include "t51test.h"
__sfr __at (0xA1) CBL;
typedef int (*fn_t) (int);
int common_add (int a, int b);
int b1 (int x) __banked;
int b2 (int x) __banked;
int b3 (int x) __banked;
int b2rec (int n) __banked;
int b3rec (int n) __banked;
