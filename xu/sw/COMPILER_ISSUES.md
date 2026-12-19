# sdcc -mt51 issues seen while building the powerdrive software image

Compiler: `../../toolchain/opt/sdcc/bin/sdcc`, 4.4.0-t51. The numbered issues are fixed in the compiler (patch
`../../toolchain/sdcc-extension-unit/patches/0007-t51-codegen-fixes.patch`); the image is built without any rewriting of the assembler
output (tools/asmfix.py is gone).

Check: `toolcheck/issues.c` (host gcc and -mt51 print the same lines, a difference is a bug),
`../../toolchain/sdcc-extension-unit/test/c/t_calls.c` (one check per issue, part of `make -C ../toolchain test`).
Find more: `toolcheck/ccfuzz.py 0 200 out [--wide] [-j N]` (random C, host gcc against -mt51 in the simulator,
reduced; `--wide`: 64-bit and signed values, pointers, structs, bit-fields, functions with a result, operands of mixed
signedness without casts, inline checksums).

Fuzz runs on the installed compiler (programs compared with host gcc): first grammar seeds 600000 to 604999, 5000 programs,
0 different; `--wide` seeds 600000 to 602999, 3000 programs, 4 different, and a fifth (603067) in the next block, which was
stopped before its end. These are open.

## Open: wrong code of the installed compiler

| seed (`--wide`) | reproducer | cause | stock 4.4.0 |
|------|-----------|-------|-------|
| 600066 | `((u32 >> 24) & 1) ^ s8_or_u16` as a 32-bit value | "get bit / byte / word" has the type unsigned char or int: the rest is computed in 16 bits (SDCCast.c) | wrong too (mcs51) |
| 601959, 603067 | `u64 <= 0x10000000000`, `u64 > 0x10000000000`: an unsigned 64-bit value against a constant whose low 32 bits are 0 | "is the limit 0" looks at 32 bits only (SDCCast.c, `(unsigned value) > 0`) | wrong too (mcs51, ds390) |
| 602504 | `p(x) != q(x) ? (uint8_t) (!k && u) : x` with u known to be 0: the result is always x | a block that became empty has a removed block as its successor, the path is lost (SDCCcflow.c, eBBSuccessors) | wrong too (mcs51, ds390) |
| 601716 | `1 & (int32_t) c` with the char c in a stack slot | c is widened to 16 bits, its slot has one byte (SDCCgenconstprop.cc, reTypeOp) | not checked |

## The structural decision (#5 to #8, #10, #15)

A 4-byte result, and a 4-byte first parameter, arrived in DPL DPH B A. The ds390 generator uses A and B as scratch in
nearly every function, so it overwrote operand bytes before it read them. Bytes 2 and 3 are now in two direct IRAM bytes,
`__t51_ret2` and `__t51_ret3`, which no generated code uses as scratch (the ds390 itself has byte 2 in DPX for the same
reason). No operand byte is in A or B any more, so the whole family is gone, not single sites. Interrupt handlers and
the FreeRTOS port save the two bytes.
The second half of the same rule: a temporary waits in A only if its use has no other operand but a literal, and a
call result stays in the return registers only if the very next iCodes use it.

## Fixed issues

"stock": seen = wrong code seen from stock SDCC 4.4.0 on the same source (port in brackets); code = the faulty lines are
in stock 4.4.0 as well, but no wrong output was seen there. Fixed for -mt51 only, the other ports keep their output (3794
compilations with -mmcs51, -mds390 and -mds400 are identical to stock 4.4.0).

| #  | reproducer | cause | stock |
|----|-----------|-------|-------|
| 1  | `float f(float x) { return x > 0 ? 1 : x < 0 ? -1 : 0; }` | ICE SDCCopt.c:312 (patch 0005) | seen (all) |
| 2  | `0xAE000400ul + (uint32_t) k * 1536` | `addc a,a` | no |
| 3  | `uint32_t f(uint32_t a, uint32_t b) { uint32_t d = a + b, e = a - d; p32(&a); return d ^ e; }` | no pointer register left for a third stack operand: it was stored through `_bp`. The result is now built in the return registers and stored afterwards | code |
| 4  | `u16 = g16()` into a spilled local while B is in use | B restored before its byte was stored: the result goes directly from DPL DPH | code |
| 5-8, 10, 15 | `id(5, g())`, `-g()`, `x - g()`, `g() ? 1 : 0`, `~g()`, `(g() - x) >> 9` | see above | no |
| 9  | `static const char *const tab[] = { "abc", 0 };` | the string literal was looked up in the code segment only, and emitted again there | no |
| 11 | `(uint32_t) a - (uint32_t) a`, `a ^ a` | algebraicOpts makes an `int` 0, whatever the type of the result | seen (ds390) |
| 12 | `(uint8_t) ((uint8_t) ((uint8_t) v << 6) >> 2)` | the iCode of `<<` lost the unsigned type | seen (mcs51, ds390) |
| 13 | `f(unsigned long)` with a loop between definition and use: the operand was 0 | killDeadCode ran on data flow sets from before optimizeOpWidth and removed the definition | code |
| 16 | lwIP ip4.c:951, the inline IP header checksum; smallest: `(i & 0xff00u) >> 8` with a negative `int i`, e.g. `SW(proto \| (ttl << 8))` with ttl >= 128 | the front end gave the unsigned literal the signedness of the left side, so the result was signed and the shift filled with ones (a variable mask was right) | seen (the type in the AST: mcs51, ds390) |

#16 was found on the board, not by the fuzzer: it cast every operand to one type. Now it also makes mixed expressions and
checksum functions; with that 19 of 40 programs differed on the compiler before the fix, 0 of 120 after it.

Found by ccfuzz.py and SDCC's regression suite while fixing the above:

| reproducer | cause | stock |
|-----------|-------|-------|
| any function with a 64-bit first parameter or result and a frame | `__t51_enter` / `__t51_leave` used r4 to r7 | no |
| `a * b` (32 bits) with the pushed operand across a 256-byte page | `_mullong` read it without setting P2; now t51/t51mul.c | no |
| shifts of xdata operands through DPTR1 | `__decdptr` always stepped DPTR0 | no |
| `f = a > b;` with f spilled | the carry was lost while the address of f was computed | no |
| `c += x; ... if (x & 7)` at the end of a loop with a spilled register | jump out of `&` without the POPs of that path (like SDCC bug 2989562) | code |
| `u64 = u8` inside one spill slot | genCast did nothing: upper bytes not written | code |
| `s.f5 = (uint8_t) t.w + 91` | a temporary got a bit-field type, `t.w` was read as bits | seen (mcs51, ds390) |
| `(uint32_t) x - 185 - 0xa8a19647ul` | the sum of the literals became a float | seen (mcs51) |
| `u64 % 0xfffffffffffffff5`, `u64 / 0x100000010` | "power of 2" judged after rounding to a double, or on 32 bits | seen (mcs51) |
| `1 & 0xffffffff5b490e07ull`, `i64 / 2`, compares of 64-bit constants | folded through a double | code |
| `(uint16_t) (k << 45)` with a constant k | folded with a shift count above the width | code |
| `(uint8_t) (a - ((uint32_t) b << 16))` | crash of the compiler: a shifted-out operand became `(b, 0)` with the type of a literal | seen (mcs51) |
| `s.f3 > uc` with the bit-field on the left | signed compare of two unsigned bytes | seen (mcs51) |
| `x24 == 1` with a 3-byte compare | peephole rules 241 put CLR A behind the first CJNE | code |
| `u64 >> n`, `%`, `<<` with a known value range | four errors in the value range analysis (SDCCgenconstprop.cc) | code |
| `a - b` with b in A | packRegsForAccUse looked at the wrong operator | code |
| `(a <= b) == 1` | "always false" (SDCC bug 3355) | seen (mcs51) |
| an `iTemp` that is a literal of more than 24 bits | printed as 24 bits with `>> 32` | code |
| `s1(a) * 2` as a return value | ICE "AOP_STR with DPTR in use" | no |
| `f(struct s)`, `f(*p)` | ICE: not implemented for an external stack | code |
| `__pdata` | paged accesses went into the external stack; now the same as `__xdata` | no |
| statics of a module linked before the one with main() | initialised before the startup cleared them: startup is in GSINIT0 | code (ds390) |
| `setjmp`, `malloc` | not usable with -mt51 | no |
| a branch 120 to 127 bytes away | peephole rules 119 to 122 move it up to 12 bytes: "Branching Range Exceeded" | code |

The compiler also never emits `MOV Rn,dir` / `MOV @Ri,dir` of a data pointer byte directly behind `INC DPTR` (the T51
then reads 00h from the data pointer that DPS does not select): a last pass over the final code, inline assembler
included, puts a NOP between. The simulators model the quirk.

## Limits (not wrong code: the compiler reports them)

No function result of struct type, no `atomic_flag`, no linear address for `__data` / `__idata` objects, 64 KB of code
without banking.

Wish: `--model-huge` for -mt51; what it needs is in `../../toolchain/sdcc-extension-unit/README.md`.
