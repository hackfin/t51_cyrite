# The extension unit in cyhdl

The extension unit (XU) sits beside an unchanged T51 and gives its programs 32-bit addresses: segments for `MOVX`, code banks behind
a small cache, a data channel and one 32-bit AHB-Lite bus. The branch `extension-unit` has it as generated Verilog
(`xu/unit/xu.v`, with a description of ports, registers and timing). Here it is written in cyhdl, in the style of `rtl/cyhdl`, with the
same ports and the same behaviour on every clock.

| file | |
|---|---|
| [xu.py](xu.py) | the unit: SFR file, segments and `MOVX`, data channel, interrupts, who gets the bus |
| [xu_fetch.py](xu_fetch.py) | the 32 KB code RAM and the cache (128 lines of 32 bytes) |
| [xu_bus.py](xu_bus.py) | one AHB transfer at a time |
| [xu_cfg.py](xu_cfg.py) | the control port: registers, access to the memories |
| [xu_ahb_slave.py](xu_ahb_slave.py) | an AHB-Lite subordinate port |
| [xu_ram.py](xu_ram.py), [xu_defs.py](xu_defs.py) | the memories; bus containers, SFR addresses, constants |
| [generate.py](generate.py) | writes the VHDL |
| [vhdl/xu.vhd](vhdl/xu.vhd) | its output with the default parameters, VHDL-2008, entity `xu` |

## Generate

    make vhdl CYHDL=/path/to/the/package
    python3 generate.py -o my.vhd --ddr-base 0x80000000 --code-base 0x8F000000 --common program.hex

The parameters of the Verilog are arguments of the Python block, so they are fixed when the VHDL is written. `--hold` is
`RUN_AT_RESET = 0`, `--common` is `COMMON_HEX`.

**Not tried with the original cyhdl.** The VHDL here comes from an independent implementation of the part of cyhdl that `rtl/cyhdl` uses.
The sources keep to constructs that also appear there, but the original may still want changes.

## Is it the same unit?

    make -C verify prove-equivalent                 # the proof: needs GHDL, yosys, Python 3
    make verify CYHDL=/path/to/the/package          # everything; also Icarus Verilog and the branch extension-unit

The reference is [verify/xu_extension-unit_branch.v](verify/xu_extension-unit_branch.v), an unchanged copy of `xu/unit/xu.v` of the branch
`extension-unit` (commit d47f890). `make -C verify check-copy` compares it with the branch.

| `make -C verify ...` | | result |
|---|---|---|
| `prove-equivalent` | `vhdl/xu.vhd`: all outputs and all 1007 register bits equal on every clock, for any inputs ([prove.py](verify/prove.py)) | proved |
| `prove-parameters` | the same with the CPU held at reset, and with other base addresses | proved |
| `lockstep` | both units with their memories, random inputs, 2 x 400000 clocks ([lockstep.v](verify/lockstep.v)) | no difference |
| `example` | the example system of the Verilog unit (T51, memory, a program using every feature) with this unit | `SD1RCWBT ok`, the same clock counts as the Verilog |
| `mutants` | 18 mistakes put into the sources, one at a time ([mutants.py](verify/mutants.py)) | the proof fails for all 18 |

What the proof rests on:

- It starts after two clocks with `rst` = 1. Before the first reset the two may differ: the generated registers have no initial values.
- The memories are taken out. What is written to them and where they are read is proved equal; that the memory cells themselves behave the
  same, and the content loaded with `--common`, is covered by the simulations only.
- It compares the netlists that GHDL and yosys make of the two sources.
