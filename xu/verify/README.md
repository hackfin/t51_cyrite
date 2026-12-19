# The equivalence proof

`rtl/` holds our T51 as generated Verilog; the original is the VHDL in [../../rtl/vhdl](../../rtl/vhdl). `make -j4 verify`
proves the one equivalent to the other, with [yosys](https://github.com/YosysHQ/yosys) and its ghdl plugin.

| unit | our Verilog | original VHDL | cells proven / unproven |
|---|---|---|---|
| md | [t51_md.v](rtl/t51_md.v) | [T51_MD.vhd](../../rtl/vhdl/T51_MD.vhd) | 79 / 0 |
| alu | [t51_alu.v](rtl/t51_alu.v) | [T51_ALU.vhd](../../rtl/vhdl/T51_ALU.vhd) | 215 / 0 |
| ram | [t51_ram.v](rtl/t51_ram.v) | [T51_RAM.vhd](../../rtl/vhdl/T51_RAM.vhd) | 4128 / 0 |
| core | [t51_core_ram16.v](rtl/t51_core_ram16.v) | [T51.vhd](../../rtl/vhdl/T51.vhd) with the units above | 1019 / 0 |
| core2 | [t51_core2_ram16.v](rtl/t51_core2_ram16.v) | the same, with the second data pointer | 1036 / 0 |
| port | [t51_port.v](rtl/t51_port.v) | [T51_Port.vhd](../../rtl/vhdl/T51_Port.vhd) | 24 / 0 |
| tc01 | [t51_tc01.v](rtl/t51_tc01.v) | [T51_TC01.vhd](../../rtl/vhdl/T51_TC01.vhd) | 65 / 0 |
| tc2 | [t51_tc2.v](rtl/t51_tc2.v) | [T51_TC2.vhd](../../rtl/vhdl/T51_TC2.vhd) | 63 / 0 |
| uart | [t51_uart.v](rtl/t51_uart.v) | [T51_UART.vhd](../../rtl/vhdl/T51_UART.vhd) | 91 / 0 |
| ref-wrap | [t51_core2_taps_ram16.v](rtl/t51_core2_taps_ram16.v) | T51.vhd with the two extra outputs of the variant `vhdl-ref` | 1157 / 0 |

**[rtl/t51.v](rtl/t51.v) is the whole core as it sits in the system**: second data pointer, 256 bytes of RAM. Its modules are cut
out of [../arty-t51/build/powerdrive_arty.v](../arty-t51/build/powerdrive_arty.v), the file that goes to Vivado.

## How the proof works

A simulation shows that two circuits agree on the inputs that were tried. This is a proof for all inputs, forever, by induction:

1. **Read both.** ghdl reads the original VHDL, yosys reads our Verilog; both become the same kind of netlist. Where the VHDL
   says "don't care", it is set to 0, the value our core gives.
2. **Pair the signals.** Every port, and every register that both sides have, is paired by name. `map/` translates our names to the
   original's. Each bit of a pair becomes one proof obligation, an "equivalence cell" (`equiv_make`).
3. **Induction.** Assume that all pairs were equal in the last four clocks, with any inputs. Show with a SAT solver that they are
   equal in the next clock (`equiv_simple`, `equiv_induct`). A register that only one side has needs no partner: it is covered
   because the pairs it feeds must stay equal.
4. **The start.** The reset state of every pair is compared on its own: one clock of reset on both sides, then bit by bit.
5. **The verdict.** `equiv_status` must report 0 unproven cells. One is enough to fail.

Together, 3 and 4 say: both start equal, and equal stays equal. The units are proven one by one, then the core with all its units
inside. The scripts are short: [eqv.sh](scripts/eqv.sh) does steps 1 to 3 and 5, [rstcheck.sh](scripts/rstcheck.sh) step 4.

## What the proof says

- **Every output port, in every clock**, for every input sequence: signals and registers of both sides are paired by name
  (`map/` lists ours and the original's), and an induction over four clocks shows that a matched state stays matched.
- **The reset state is the same**, checked separately. Registers the original does not reset are not reset in ours either.
- **The core is proven with a 16-byte RAM** (`RAMAddressWidth` 4) to keep the run in minutes. The rest of the core does not
  depend on the size, and the RAM is proven alone at its full 256 bytes. `make t51` is the same proof for `t51.v` at full size.
  That one has not been run to its end on this version yet.
- A deliberately wrong core fails the proof (tried with changed instructions in the ALU and the core).

Quirks of the original are kept, because the proof demands it: for example `DIV AB` gives a wrong result when A and B have
been stable for 13 clocks or more (the step counter in `T51_MD.vhd` wraps).
