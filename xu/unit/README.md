# The extension unit: 32 bits beside an 8051

[xu.v](xu.v) is one Verilog file without vendor primitives. It sits next to an unchanged 8051 core of the T51 family and gives its
programs 256 MB of data through segments, code banks behind an instruction cache, and a 32-bit bus to memory and devices.

![The unit between the CPU and the 32-bit bus](dia_unit.svg)

[example/](example/) is the smallest system: the T51, this unit and a memory model. `make -C example` runs a program on it that uses
every feature (Icarus Verilog), once from the start and once loaded through the control port.

## Parameters

| parameter | default | |
|---|---|---|
| `DDR_BASE` | `32'h8000_0000` | where data address 0 lies on the bus |
| `CODE_BASE` | `32'h8F00_0000` | where code bank 0 lies on the bus; a bank has 32 KB |
| `RUN_AT_RESET` | `1` | 0: the CPU stays in reset until a loader sets `RUN` through the control port |
| `COMMON_HEX` | `""` | a `$readmemh` file with the program for code 0000h-7FFFh |

Memory inside: 32 KB of code, 16 KB of data, a 4 KB instruction cache (128 lines of 32 bytes, direct-mapped).

## Ports

One clock, `clk`. `rst` is synchronous and active high. All inputs are sampled at the rising edge.

### To the CPU

The names in the second column are those of `T51.vhd` (`DualBus` 1, `SecondDPTR` 1, `tristate` 0).

| port | T51 | width | direction | |
|---|---|---|---|---|
| `cpu_rst` | `Rst_n`, inverted | 1 | out | reset of the CPU |
| `cpu_ready` | `Ready` | 1 | out | low: the CPU waits |
| `rom_addr`, `rom_data` | `ROM_Addr`, `ROM_Data` | 16, 8 | in, out | code fetch; the byte comes one clock after its address |
| `ram_addr` | `RAM_Addr` | 16 | in | `MOVX` address |
| `ram_rd`, `ram_wr` | `RAM_Rd`, `RAM_Wr` | 1 | in | `MOVX` strobes, held while `cpu_ready` is low |
| `ram_wdata`, `ram_rdata` | `RAM_WData`, `RAM_RData` | 8 | in, out | `MOVX` data |
| `movx_ri` | *not a port* | 1 | in | the `MOVX` is `MOVX @Ri`: bit 1 of the instruction register |
| `dptr_sel` | *not a port* | 1 | in | the data pointer in use: the next value of `DPS` |
| `sfr_addr` | `SFR_Addr` | 7 | in | SFR address without its top bit (80h = 0) |
| `sfr_wr`, `sfr_wdata` | `SFR_Wr`, `SFR_WData` | 1, 8 | in | a write; its address is the `sfr_addr` of the clock **before** |
| `sfr_rdata` | `SFR_RData_in` | 8 | out | read data for the `sfr_addr` of this clock; 0 for registers that are not here |
| `int_trig` | `Int_Trig` | 7 | out | interrupt requests, already masked by `XIE` |
| `iram_wr`, `iram_addr`, `iram_wdata` | `IRAM_Wr`, ... | 1, 8, 8 | in | a copy of the internal RAM's writes, for a debugger; tie to 0 if not needed |

The original T51 lacks `movx_ri` and `dptr_sel`. [t51_taps.patch](../arty-vhdl-ref/vhdl/t51_taps.patch) adds them as two outputs that
change nothing else; our Verilog of the core ([t51.v](../verify/rtl/t51.v), module `t51_core_8_1`) has them.

### Interrupt sources

`irq0`, `irq1`, `irq2`, `irq4`: levels, high while the request stands, to the 8051 vectors 0003h, 000Bh, 0013h and 0023h. Vector 001Bh is
the unit's own (a bus error). They pass only after the program has written `XMODE`.

### The 32-bit bus

`m_*` is an AHB-Lite manager: single transfers (`HTRANS` is IDLE or NONSEQ, no bursts), one at a time, 8, 16 or 32 bits, little endian.

| port | width | direction | |
|---|---|---|---|
| `m_haddr`, `m_htrans`, `m_hwrite`, `m_hsize` | 32, 2, 1, 3 | out | address phase |
| `m_hwdata`, `m_hwstrb` | 32, 4 | out | data phase; `m_hwstrb` marks the bytes written (as in AHB5), a byte is repeated on all four lanes |
| `m_hrdata`, `m_hready`, `m_hresp` | 32, 1, 1 | in | an error response is kept in `XSTAT`, a load then reads 0 |

### The control port

`cfg_*` is an AHB-Lite subordinate for a loader or debugger. Tie `cfg_hsel` to 0 and `cfg_hready` to 1 to leave it out. It decodes address
bits 16:0; 32-bit accesses.

| offset | name | | |
|---|---|---|---|
| 0x000 | `ID` | r | 5854_0001h |
| 0x004 | `CTRL` | rw | bit 0 `RUN` (0: the CPU is in reset), 1 `HALT`, 2 stop at a bus error |
| 0x008 | `STATUS` | r | bit 0 halted, 1 bus error |
| 0x010 | `CBASE` | rw | `CODE_BASE` at reset |
| 0x028, 0x02C | `BPADDR`, `BPCTL` | rw | a breakpoint: code address (bank in the upper half), enable in bit 0 |
| 0x030, 0x034 | `CYCLE` | r | clocks since the start, 64 bits |
| 0x038 | `PC` | r | the last fetch address, bank in the upper half |
| 0x100-0x1FF | | r | the internal RAM as last written |
| 0x8000-0xFFFF | | w | code 0000h-7FFFh, while `RUN` is 0 |
| 0x10000-0x13FFF | | rw | the 16 KB of data RAM, while the CPU is held or halted |

`halted` is high while `HALT`, the breakpoint or a bus error stops the CPU.

## Timing

![A MOVX read from the bus, and a data channel command](dia_unit_timing.svg)

- **Code below 8000h and on-chip data** never wait.
- **A cache miss** holds `cpu_ready` low for eight word reads.
- **`MOVX` to the bus:** the transfer starts one clock after the strobe. With w wait states the CPU waits 3 + w clocks, and
  `ram_rdata` is valid in the clock `cpu_ready` is high again.
- **The data channel:** `cpu_ready` falls in the clock of the write to `XCMD` and rises when the result is in `XD`.

## For the program

| SFR | name | reset | |
|---|---|---|---|
| 8Fh | `XID` | 51h | identification |
| 91h-93h, 94h-96h | `XW0`, `XW1` | 0 | bus address bits 31:14 and 31:15 of the two data windows |
| 97h | `XWCTL` | 0 | bit 0 enables window 0, bit 1 window 1 |
| A1h, A2h | `CBL`, `CBH` | 0 | the code bank at 8000h-FFFFh |
| A3h | `XCCTL` | | writing 1 empties the instruction cache |
| A8h | `XIE` | 0 | interrupt enables, as the 8051's `IE` |
| A9h | `XMODE` | 0 | write 81h once at the start |
| B1h, B2h | `DSEG` | 0 | segment of `MOVX @DPTR`, data pointer 0 |
| B3h, B4h | `DSEG1` | 0 | the same, data pointer 1 |
| B5h, B6h | `SSEG` | 0 | segment of `MOVX @Ri` |
| D8h | `XSTAT` | 0 | bit 1: a bus error, writing 1 clears it |
| E1h-E4h | `XA` | 0 | the data channel's address |
| E5h, E6h | `XOF` | 0 | its displacement |
| E7h | `XCMD` | | its command: bits 1:0 size, 2 write, 3 sign-extend, 4 add `XOF`, 5 advance `XA` |
| F1h-F4h | `XD` | 0 | its data |

Data address = `segment x 4096 + offset`, at `DDR_BASE` on the bus; below 4000h it is the on-chip RAM. With segment 0, offsets
4000h-7FFFh and 8000h-FFFFh are the two windows. More for the programmer, and what a C compiler makes of it:
[abi-t51.md](../../toolchain/doc/abi-t51.md).

## License

BSD 2-Clause, [LICENSE](LICENSE); the text is also at the top of `xu.v`, so the file can travel alone.
