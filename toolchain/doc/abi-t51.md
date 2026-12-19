# The T51 with the extension unit: what a program sees

For `sdcc -mt51` on the Arty A7-100T. The CPU is an unchanged 8051 (the T51, with its second data pointer); everything below
that an 8051 does not have is in the extension unit (XU) beside it, reached through special function registers (SFRs).

## Data: segments

A 16-bit data address gets a segment; address in DDR3 = `segment x 4096 + offset`, 28 bits, 256 MB.

| access | segment register | SFR |
|---|---|---|
| `MOVX @DPTR`, data pointer 0 | `DSEG` | B1h low, B2h high |
| `MOVX @DPTR`, data pointer 1 (`DPS`.0 = 1) | `DSEG1` | B3h, B4h |
| `MOVX @Ri`, with P2 as the high byte | `SSEG` | B5h, B6h |

- Segments overlap every 4 KB. A 32-bit address splits into `segment = address >> 12` and `offset = address & 0FFFh`; from there
  `INC DPTR` walks 60 KB before the segment has to change.
- The first 16 KB (addresses 0000h-3FFFh, through any segment) are RAM on the chip, without waiting.
- With segment 0, 4000h-7FFFh and 8000h-FFFFh are two windows that can be placed anywhere on the 32-bit bus (`XW0B0..2` 91h-93h,
  `XW1B0..2` 94h-96h, enabled by `XWCTL` 97h). The software image points them at DDR3 4000h-FFFFh, so that segment 0 and a 32-bit
  pointer see the same bytes.

## Code: banks

| code address | content |
|---|---|
| 0000h-7FFFh | the common area: 32 KB on the chip; vectors, start-up, helpers, hot functions |
| 8000h-FFFFh | a 32 KB bank in DDR3, at `CBASE + bank x 32 KB`, through a 4 KB instruction cache; the bank is `CBL` (A1h), high byte `CBH` (A2h) |

`CBL` is written only by code in the common area. The linker places bank n at `n x 10000h + 8000h`.

## The data channel: 32 bits at once

Devices, and memory outside C's reach, are accessed with one SFR command. A write to `XCMD` starts one bus transfer, and the CPU
waits until it is done.

| SFR | name | |
|---|---|---|
| E1h-E4h | `XA0..3` | the 32-bit address |
| E5h, E6h | `XOFL`, `XOFH` | a signed 16-bit displacement |
| E7h | `XCMD` | bits 1:0 size (byte, half, word); 2 write; 3 sign-extend; 4 add the displacement; 5 advance `XA` afterwards |
| F1h-F4h | `XD0..3` | the 32-bit data |

A misaligned or unmapped address sets `BERR` in `XSTAT` (D8h, bit 1).

## Interrupts

The 8051's own interrupt system, with `XIE` (A8h) laid out like the 8051's IE: bit 7 enables all, bit n line n.

| line | vector | source | cleared by |
|---|---|---|---|
| 0 | 0003h | Ethernet MAC | its status register |
| 1 | 000Bh | timer (`mtime >= mtimecmp`) | a later `mtimecmp` |
| 2 | 0013h | software interrupt (`msip`) | writing 0 |
| 3 | 001Bh | a bus error, when it does not halt | `XSTAT` |
| 4 | 0023h | serial port | reading or writing the port |

All sources are levels: a handler clears its source before `RETI`.

## Start

The T51 starts at 0000h. The start-up code checks `XID` (8Fh) = 51h and writes 81h to `XMODE` (A9h): mode "t51", locked until the next
reset. **Without it the XU passes no interrupt on.** `XMODE` bits 1 and 2 are reserved for the steps below.

## What the compiler does

- **Types.** `int` 16, `long` 32 bits, `float` IEEE single. A data pointer is 4 bytes, a plain 32-bit address. A function pointer is
  3 bytes: address and bank.
- **Pointers** are split into segment and offset when they are used; the split is kept while it stays valid. Between functions
  `DSEG` = `DSEG1` = 0, so a static variable is a plain `MOVX`.
- **Calls.** The first parameter and the result travel in `DPL`, `DPH` and two bytes of internal RAM (`__t51_ret2`, `__t51_ret3`);
  the other parameters are on the external stack.
- **Stack.** Locals and parameters live on an external stack at `SSEG`, `P2:Ri`, with 16-bit stack and frame pointers; every function
  is reentrant. The 8051's own stack holds return addresses and saved registers only.
- **Banked calls** go through a small routine in the common area that saves the caller's bank and restores it.
- **Constants and strings** are data, copied to RAM at the start; a data pointer never points into code.
- **Interrupt handlers** save the accumulators, both data pointers, all segment registers and the compiler's scratch bytes.
- **Statics** stay below 64 KB. Larger data is allocated at run time and reached through pointers.
- **Not used:** `DIV AB` (the T51's divider is wrong when A and B have been stable for 13 clocks or more; division is done in software),
  and `JMP @A+DPTR` only with A = 0.

## Intel's steps

| Intel | inside Intel's CPU | here, beside the CPU | state |
|---|---|---|---|
| 8086 | CS, DS, ES, SS; `segment x 16 + offset`, overlapping | `CBL`, `DSEG`, `DSEG1`, `SSEG`; `segment x 4096 + offset` | works |
| 8086 | segment override prefix | `DPS` picks `DSEG` or `DSEG1`; `MOVX @Ri` takes `SSEG` | works |
| 8086 | prefetch queue | the instruction cache of the code window | works |
| 80386 | 32-bit addresses, flat model | 32-bit pointers in C, the 32-bit data channel | works |
| 80286 | descriptors: base, limit, rights | a segment write would be a selector (`XMODE` bit 1) | reserved, not built |
| 80386 | paging | a lookup behind the segment addition (`XMODE` bit 2) | reserved, not built |

## The 32-bit bus

| address | device |
|---|---|
| 0x0200_0000 | timer: `msip` +0, `mtimecmp` +0x4000, `mtime` +0xBFF8 |
| 0x1000_0000 | serial port, 16550, registers 4 bytes apart; divisor 1 = 115200 baud |
| 0x1001_0000 | LEDs (+0), buttons (+8) |
| 0x1003_0000 | Ethernet MAC: the register layout of the Synopsys DWC Ethernet QoS, one DMA channel |
| 0x1004_0000 | the XU's control port: run, halt, status, breakpoint, loading of the common area (for the debugger) |
| 0x1005_0000 | the 16 KB of on-chip data RAM, while the T51 is held or halted |
| 0x8000_0000 | DDR3, 256 MB; code banks from 0x8F00_0000 |
| 0xA000_0000 | the same DDR3; the Ethernet buffers are used through this one |

## Loading a program

`xu/scripts/pdload.py` (`make -C xu load`) is a bus master over Ethernet or JTAG. It holds the T51, writes the common area and the
banks, and lets it run. An image is an Intel HEX file or a small manifest, `load.json`, which lists one HEX file per bank.
