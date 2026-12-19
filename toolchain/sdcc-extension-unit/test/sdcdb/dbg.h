/* dbg.h - the program of the sdcdb test: main in the common area, mul / sumto in bank 1, work in bank 2.
   run_sdcdb.py computes every expected value from its own model of this program, and finds the lines by
   the marks in the comments. */
struct rec { unsigned char tag; int count; long sum; int hist[3]; struct rec *self; };
typedef int (*op_t) (int, int);
extern struct rec gr;
extern op_t op;
int mul (int v, int f) __banked;
int sumto (int n) __banked;
int work (struct rec *p, int n) __banked;
