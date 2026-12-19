<picture><source media="(prefers-color-scheme: dark)" srcset="img/powerdrive_dark.png"><img alt="powerdrive" src="img/powerdrive.png" width="450"></picture>

# powerdrive: a 32-bit system with DDR3 and Ethernet around an unmodified T51 (Arty A7-100T)

An experiment: how far does an 8-bit 8051 get when everything it lacks is added *outside* the CPU? It runs FreeRTOS,
lwIP and a BASIC over telnet, from 256 MB of DDR3.

## Three results

1. **The CPU is verified equivalent to the original T51.** The core was rewritten in a new hardware language and then
   [proven against the original VHDL with yosys](verify/README.md#how-the-proof-works): every port, clock by clock, and
   the reset state, with no unproven cell. The 8051 in this system *is* the T51, so any difference in what it can do comes from outside the core.
   A second variant puts the original VHDL into the same system.

   *Source:* our core as Verilog, [verify/rtl/t51.v](verify/rtl/t51.v); the original,
   [rtl/vhdl/T51.vhd](../rtl/vhdl/T51.vhd); the proof, to be repeated with `make verify`: [verify/](verify/README.md).
2. **Intel's path from 8 to 32 bits, replayed in an extension unit.** What Intel built into the CPU, step by step,
   the unchanged 8051 puts on as [extension glasses](unit/README.md):

   | Intel's step | in the extension unit (XU) | state |
   |---|---|---|
   | 8086: segment registers, overlapping segments | code, data, extra and stack segments of 16 bits, address = segment x 4096 + offset: 256 MB | works |
   | 8086: segment override | the 8051's second data pointer selects the extra segment | works |
   | 80386: 32-bit flat addresses | 32-bit pointers in C, a 32-bit data channel to memory and devices | works |
   | 80286: descriptors, protection | a mode bit, the place in the address path | reserved, not built |
   | 80386: paging | a mode bit, the place in the address path | reserved, not built |

   *Source:* the extension unit as one Verilog file for any system, [unit/xu.v](unit/xu.v), with its
   [interface](unit/README.md) and an [example](unit/example/); its registers and the comparison with Intel's
   steps, [abi-t51.md](../toolchain/doc/abi-t51.md#intels-steps).

3. **An SDCC port that runs unchanged C.** `sdcc -mt51` gives C 32-bit pointers, code banks and a large stack on the
   8051. FreeRTOS and lwIP compile from their unmodified upstream sources (about 540 KB of code with the BASIC); only
   the usual port layer, the configuration and the drivers are new. On the board a key typed over telnet is echoed in
   about 13 ms. The compiler is tested with random C programs against gcc; a few rare
   wrong-code cases are known and listed.

   *Source:* the port as [patches to SDCC 4.4.0](../toolchain/sdcc-extension-unit/patches/) with its
   [tests](../toolchain/sdcc-extension-unit/test/); the [software image](sw/) with the script that fetches the
   unmodified [FreeRTOS and lwIP](sw/fetch.sh); the [compiler bugs found and fixed](sw/COMPILER_ISSUES.md).

## The calculator over telnet

The BASIC, in the style of BASIC-52 behind a calculator screen, on the Arty; `telnet 192.168.77.51`.

| calculator | plain text, with a small program |
|---|---|
| ![The calculator screen in a telnet session: SIN(30)*8 gives 4, and 1+2*3 is being typed](img/telnet_lcd.png) | ![A BASIC program listed and run in a telnet session: squares and square roots of 1 to 5](img/telnet_basic.png) |

## How it works

powerdrive puts the T51, the 8051 core of this repository, **unchanged**, into a 32-bit system on a Digilent Arty
A7-100T: 256 MB of DDR3, Ethernet, a timer, a UART console and a debug port. The core keeps its 8-bit data path,
its 16-bit code and xdata spaces and its own interrupt logic. Everything new sits outside it in one block, the
**XU (extension unit)**, which the core reaches through its SFR bus, its MOVX port and its code-fetch port, and
which stalls it through `ready` when memory is slow. The core in this bundle is the T51 ported to l8 and proven
equivalent to the reference VHDL (`rtl/vhdl/T51.vhd`) at every port; a second variant builds the very same SoC
around the reference VHDL itself.

**This is work in progress.** What works today and what does not is in [Status](#status).

Programs are written in C and compiled with `sdcc -mt51` ([../toolchain/](../toolchain/)); what it makes of the
extension unit is in [The compiler's ABI](#the-compilers-abi).

## What is in this directory

| path | what |
|---|---|
| `arty-t51/build/` | the Vivado inputs of variant **t51** (the l8 T51): `top.v` (board top: clocks, MIG wrapper, Ethernet, JTAG, UART), `powerdrive_arty.v` (the SoC: T51, XU, CLINT, 16550, GPIO), `top.xdc`, `top.tcl` (the flow), `mig7series.prj` (the MIG DDR3 configuration, generated into IP by `top.tcl`) |
| `arty-vhdl-ref/` | variant **vhdl-ref**: the same SoC with the reference T51 VHDL; `vhdl/` holds our wrapper and the two-tap patch, the VHDL itself is fetched by `scripts/fetch_vhdl_ref.sh` from the pinned upstream commit |
| `bit/` | bitstreams: `arty-<variant>.bit` with a `.txt` saying what it was built from, when present |
| `unit/` | the extension unit alone, to use in other systems: `unit/xu.v`, its interface, a small example |
| `verify/` | the equivalence proof: our T51 as Verilog (`verify/rtl/t51.v` and one file per unit), the scripts, the results |
| `sw/` | the software image: the FreeRTOS port, the lwIP drivers, telnet, the BASIC, and a simulator test of all of it |
| `LICENSE`, `LICENSE.T51` | BSD 2-Clause for our files; the notice of the T51's authors |
| `scripts/` | `fetch_vhdl_ref.sh` (the reference VHDL), `pdload.py` (debug-port loader, when present) |
| `img/` | the poster (`.svg` sources, `.png` light and dark) |
| `Makefile` | `make synth`, `prog`, `detect`, `console`, `ping`, `arp`, `telnet`, `sw`, `load`, `verify`, `fetch-ref`, `clean` |

All Verilog here is generated (l8i `--emit vivado,arty_a7_100`); it is exactly what the in-tree board build hands
to Vivado. It is not meant to be edited.

## Quick start

You need: an Arty A7-100T, one micro-USB cable, Vivado (tested with 2026.1; the free edition covers the xc7a100t)
for `make synth`, `openFPGALoader` for `make prog`, `picocom` (or `screen`) for the console. For the network part:
an Ethernet port on the PC and a cable (see [Network setup](#network-setup)).

```sh
make                           # the list of targets
make synth                     # VARIANT=t51 (default) -> bit/arty-t51.bit, 10-20 minutes
make prog                      # load it (volatile); SERIAL=<FTDI serial> if several boards are plugged in
make console                   # 115200 8N1 on the Arty's second FTDI port: the banner, memtest, ticks
make -C ../toolchain           # the C compiler, sdcc -mt51 (about 5 minutes, once)
make sw load telnet            # build FreeRTOS + lwIP + BASIC, load it over Ethernet, talk to it
make synth VARIANT=vhdl-ref    # the same SoC with the reference VHDL T51 (fetches it first)
```

## The bench

![The bench: a Linux PC and the Arty, joined by one USB cable (JTAG and the serial console) and an Ethernet cable](img/dia_bench.svg)

One USB cable carries JTAG (FPGA configuration, and the debug engine's JTAG path) and the UART console (FTDI port
1, `/dev/ttyUSB1` when it is the only FTDI device, or `/dev/serial/by-id/*Digilent*if01*`). The Ethernet port
reaches two endpoints on the board that share one PHY: the **debug engine** in hardware at 192.168.77.50, and the
**T51's own network stack** (lwIP on FreeRTOS, through the EMAC) at 192.168.77.51. The second one
answers once the software image is loaded (`make sw load`).

## Inside the FPGA

![Inside the FPGA: the T51 core, the extension unit beside it, the 32-bit bus with its devices, the debug engine, DDR3](img/dia_fpga.svg)

- **T51 core**: the proven 8051, one byte fetched per clock, stalled by `ready` on cache misses and XU commands.
  It does all arithmetic; the XU never computes on register values (it forms addresses, steers byte lanes,
  sign-extends loads, gates interrupts and stalls, as a bus bridge, cache or MMU would).
- **XU** ([as a file of its own, with its interface](unit/README.md)): maps code (a 32 KB common area in block RAM, a 32 KB bank window into DDR3 selected by `CBANK`), data
  (the 32-bit data channel `XA`/`XOF`/`XCMD`/`XD`, segment-register MOVX, local xdata RAM) and interrupts.
- **Clocks**: the board's 100 MHz feeds the MIG; its `ui_clk` (81.25 MHz) runs the memory side; the T51 complex
  runs at `ui_clk / 2` = 40.6 MHz. Banked code goes through an instruction cache in the XU; data goes straight to
  the bus.
- **Debug engine**: a bus master on the T51's own 32-bit bus (DDR3, devices, the XU's control port), reached by UDP
  (192.168.77.50, port 0x8E92) or by JTAG (BSCANE2 USER2): it loads an image, sets the start mode, runs, halts and
  resets the core, reads its PC. The one PHY is split by the EMAC's receive filter: frames to the debug MAC
  02:00:4c:38:00:50 go to the debug engine, the rest to the EMAC's DMA ring (lwIP), broadcasts (ARP) to both.

## Network setup

The checks below for 192.168.77.50 work as soon as the bitstream is loaded; those for 192.168.77.51 (`make ping`,
`make telnet`) need the software image (`make sw load`).

### Addresses

| endpoint | IPv4 | MAC | answers |
|---|---|---|---|
| host PC, the Ethernet port wired to the Arty | 192.168.77.1/24 (static) | the NIC's own | - |
| debug engine (hardware in the EMAC's receive filter, up after `make prog`, also while the T51 is held or crashed) | 192.168.77.50 | 02:00:4c:38:00:50 | ARP and its UDP ports; **no ICMP** (it does not answer ping) |
| T51 network stack (lwIP on FreeRTOS) | DHCP first; after 3 s without a lease the static 192.168.77.51/24, gateway .1 | 02:00:4c:38:00:51 (set by the software) | ARP, ICMP echo, TCP port 23 (telnet) |

All three sit in 192.168.77.0/24. The board never routes; nothing outside that subnet is needed.

### Direct cable or switch

![Two ways to connect: a direct cable, or a switch with other machines](img/dia_link.svg)

The Arty's PHY runs 10/100 Mbit/s (MII); a 1 Gbit/s NIC negotiates down by itself. A USB Ethernet dongle works
as the host side. On a direct cable there is no DHCP server, so the T51 falls back to .51 after 3 seconds.

### Host configuration, `ip` (temporary, until reboot)

Find the interface with `ip -br link` (often `enp3s0`, `eth1`, or `enx...` for a USB dongle):

```sh
IF=enp3s0
sudo ip addr flush dev $IF
sudo ip addr add 192.168.77.1/24 dev $IF
sudo ip link set $IF up
ip -br addr show $IF                     # 192.168.77.1/24, state UP once the Arty is configured
```

### Host configuration, NetworkManager (persistent)

```sh
nmcli con add type ethernet ifname $IF con-name arty \
      ipv4.method manual ipv4.addresses 192.168.77.1/24 ipv4.never-default yes ipv6.method disabled
nmcli con up arty
```

`ipv4.never-default yes` keeps the default route on your normal uplink. Do not set a gateway or DNS here.
If NetworkManager keeps taking the interface back to DHCP, check that no second profile claims it
(`nmcli con show`), and delete or deactivate that one.

### ARP

The debug engine answers ARP for 192.168.77.50 in hardware as soon as the FPGA is configured; there is nothing to
set on the board. Check from the host:

```sh
make arp                                  # ip neigh for .50 and .51, and arping .50 if installed
sudo arping -I $IF -c 2 192.168.77.50      # "Unicast reply from 192.168.77.50 [02:00:4C:38:00:50]"
```

If the address is taken over by another device (a second Arty, an old lease), the reply shows a different MAC.
A static entry pins it: `sudo ip neigh replace 192.168.77.50 lladdr 02:00:4c:38:00:50 dev $IF`.

### Firewall

Outgoing telnet (TCP 23) and ping need no rule. The debug port answers UDP datagrams from the board back to the
host's source port; a stateful firewall lets those replies in, but a strict input policy may drop board-initiated
traffic (console datagrams). Allow the subnet on that interface:

```sh
sudo ufw allow in on $IF from 192.168.77.0/24                        # ufw
sudo firewall-cmd --zone=trusted --change-interface=$IF              # firewalld
sudo nft add rule inet filter input iifname "$IF" ip saddr 192.168.77.0/24 accept   # plain nftables
```

### Checks

```sh
make ping                                  # ping -c 3 192.168.77.51: answered once the lwIP image runs
make telnet                                # telnet 192.168.77.51 23: once the lwIP image runs
sudo tcpdump -ni $IF -e arp or udp or icmp # watch what goes on the wire
```

| symptom | check first |
|---|---|
| no ARP reply from .50 at all | FPGA not configured (`make prog`), link down (`ip -br link`: NO-CARRIER), wrong interface |
| ARP reply from .50, but `ping 192.168.77.50` fails | expected: the debug engine has no ICMP |
| ARP from .50 but none from .51 | the T51 software is not running a network stack (`make sw load`) or still waiting for DHCP (3 s) |
| telnet connects, then closes | only one telnet session at a time |

## Boot and load flow

![From sources to telnet in five steps: make synth, make prog, the self test, make load, FreeRTOS with lwIP](img/dia_boot.svg)

## The two variants

| `VARIANT` | T51 core | source | how it is checked |
|---|---|---|---|
| `t51` (default) | the T51 ported to l8 | generated Verilog in `arty-t51/build/` | proven equivalent to `T51.vhd` (yosys + ghdl, k-induction over the paired registers and outputs; the core with a 16-byte internal RAM, the 256-byte RAM on its own) |
| `vhdl-ref` | the reference VHDL | github.com/hackfin/t51_cyrite at commit `85f0575` (`rtl/vhdl/T51*.vhd`), fetched at synth time, `T51.vhd` patched with two observation taps (`vhdl/t51_taps.patch`) | it is the reference; the same test programs print the same lines on both cores in simulation |

A third variant, `t51-debug` (our core with hold, single step and trace), is planned and not part of this export.

The taps are outputs only: `XMOVX_Ri <= Inst(1)` (`MOVX @Ri` vs. `MOVX @DPTR`) and `XDPS <= next_DPS` (the DPTR
in use), which the XU needs to pick the segment register. Nothing else in the VHDL changes.

## The compiler's ABI

The registers and the memory map are in [abi-t51.md](../toolchain/doc/abi-t51.md); this is the model.

**Memory spaces.** The T51's own spaces stay: IRAM (data 30h-7Fh, idata, bits, four register banks), SFRs, code
and xdata. The XU adds a flat 32-bit space behind segment registers, the way the 8086 added segments to the 8080
model: the core keeps 16-bit addresses, the XU forms the long ones.

![How a 16-bit address reaches 256 MB: DSEG, DSEG1 or SSEG for data, CBANK for code](img/dia_segments.svg)

| SFR | name | role |
|---|---|---|
| B1h, B2h | `DSEGL`, `DSEGH` | segment of `MOVX @DPTR` while DPS.0 = 0 (DS) |
| B3h, B4h | `DSEG1L`, `DSEG1H` | segment of `MOVX @DPTR` while DPS.0 = 1 (ES) |
| B5h, B6h | `SSEGL`, `SSEGH` | segment of `MOVX @Ri`: the external stack (SS) |
| A1h, A2h | `CBL`, `CBH` | code bank (CS); t51 uses CBL only: 256 banks of 32 KB |
| 86h | `DPS` | the core's second DPTR select; the XU sees which DPTR is in use through a tap |

- **Overlapping segments.** Address = `segment · 4096 + offset16`, so 64 KB segments overlap in 4 KB steps and
  16 + 12 bits cover the Arty's 256 MB. A linear address `lin` is normalized as `seg = lin >> 12`,
  `off = lin & 0FFFh`; from there `INC DPTR` walks 60 KB without touching the segment. Rule: no object larger
  than 60 KB; the allocator needs no other boundary care. Segment 0000h means the old 64 KB xdata map (local RAM
  0000h-3FFFh, windows W0/W1), so stock `-mmcs51` programs run unchanged.
- **Pointers.** Data pointers are 4 bytes, plain 32-bit addresses; `sizeof(void *)` = 4, as FreeRTOS and lwIP
  expect. They are split into segment and offset when used. `int` stays 16-bit, `long` 32-bit. Function pointers are 3 bytes
  `{addr16, bank8}`.
- **Code generation.** The compiler tracks which segment each register holds and reloads it only on change, then
  uses plain `MOVX`: a far byte in a new segment is `MOV DSEGL; MOV DSEGH; MOV DPTR; MOVX` (10 bytes), the next
  byte `INC DPTR; MOVX` (2 bytes). No 24-bit calls: calls are 16-bit inside the common area or one bank.
- **Banked calls.** A call into another bank goes through `__sdcc_banked_call` in the common area: it pushes the
  caller's `CBL`, writes the callee's bank and "returns" into the callee; `__sdcc_banked_ret` pops `CBL`. Banks are
  linked at `n * 10000h + 8000h` and loaded at `CBASE + n * 8000h`.
- **Stack.** The IRAM stack holds only return addresses and saved registers. Reentrant locals and parameters
  (`--stack-auto` is the default of the port) live on the external stack at `{SSEG, P2:R0}` with a 16-bit stack
  pointer; a FreeRTOS task stack is a range inside one segment.
- **Interrupts.** The native 8051 interrupt system is used: `XIE` (A8h, the 8051 IE layout, `EA` = AFh) gates
  the XU's sources onto `int_trig`: EMAC on line 0 (0003h), CLINT timer on line 1 (000Bh, the timer-0 vector),
  CLINT software interrupt on line 2, XU bus error on line 3, UART on line 4 (0023h, the serial vector). All
  sources are levels: a handler clears its source before `RETI`. Every `__interrupt` function saves and restores
  `DPS` and the six segment bytes (like `PUSH DS` on x86), so main code may change a 2-byte segment without
  masking interrupts.
- **T51 quirks.** `DIV AB` is replaced by `LCALL __t51_divab` (the T51 divider is only correct within a window and
  keeps counting through stalls); `JMP @A+DPTR` only after `CLR A`; a post-link check rejects 84h, A5h and a bare
  73h.

**The Intel lineage.** The core stays the 8051; each step Intel took from the 8080 to the 386 is taken as state of
the XU, selected by `XMODE` bits the way the 386 kept the 8086 behind CR0:

| Intel step | inside Intel's CPU | here, in the XU | status |
|---|---|---|---|
| 8086 | CS DS SS ES; `seg · 16 + off`, overlapping | CBANK DSEG DSEG1 SSEG; `seg · 4096 + off16` (28 bits = 256 MB) | now |
| 8086 | segment override prefixes | DPS selects DSEG / DSEG1 (DS / ES); `MOVX @Ri` uses SSEG (SS) | now |
| 8086 | prefetch queue | the code-window I-cache | now |
| 80286 | selectors, descriptor tables, limit checks (#GP) | `XMODE.PE`: a segment write is a selector; base, limit, rights from a descriptor table; a limit violation raises the XU fault line | reserved (XMODE bit 1) |
| 80386 | 32-bit registers, flat model | 32-bit pointers in C and the 32-bit data channel | now |
| 80386 | paging, TLB | `XMODE.PG`: the linear address goes through a TLB | reserved (XMODE bit 2) |
| 8087 | coprocessor watching the instruction stream | an optional 32-bit MUL / DIV unit on the SFR bus | idea |

## Rebuilding

`make synth` runs `top.tcl` in `arty-<variant>/build/`: it generates the MIG IP from `mig7series.prj` (once; the
synthesized IP is reused while the `.prj` is unchanged), synthesizes, places and routes with physical
optimization when timing is missed, writes `top_timing.rpt`, `top_utilization.rpt` and `top.bit`, and the
Makefile copies the bitstream to `bit/`. Vivado is found on the PATH, through `XILINX_VIVADO`, or in the usual
install directories; `VIVADO=/path/to/vivado` overrides.

## Status

Exported 2026-12-19. This bundle is a snapshot of work in progress and will be exported again.

| part | state |
|---|---|
| T51 core (l8) | done: proven equivalent to the reference VHDL, also with the second DPTR the XU uses; the two XU taps are extra outputs. This export always carries the last proven revision |
| XU + SoC on the Arty (variant t51) | runs on the board at 40.6 MHz with DDR3, Ethernet and the debug port; timing met |
| variant vhdl-ref | exported: the reference T51 (VHDL, fetched at synth time) in the same SoC. This SoC with it passes its simulation tests; not run on the board yet, and not built in Vivado yet (no timing result) |
| bitstream | none in this export: `make synth` builds it (10-20 minutes) |
| debug port (Ethernet UDP + JTAG) and loader | works on the board, both ways (about 6 MB/s over Ethernet, 0.2 MB/s over JTAG): UDP 192.168.77.50 through the EMAC's receive filter, and JTAG USER2. In simulation the JTAG path passes its test: load, run, halt, peek, poke, resume. `make load` and `make status` speak UDP; `JTAG=1` needs a proxy that is not in this export |
| EMAC | runs on the board under lwIP (ping, TCP) |
| FreeRTOS + lwIP + telnet + BASIC image | runs on the board (built with `sdcc -mt51`, loaded through the debug port): telnet to the calculator BASIC, a key is echoed in about 13 ms. Build and load it with `make sw load` |
| the compiler, `sdcc -mt51` | builds from this export; 9/9 C tests and a debugger session pass on the simulator; FreeRTOS, lwIP and the BASIC built with it run on the board. Four rare wrong-code cases are open, listed in [sw/COMPILER_ISSUES.md](sw/COMPILER_ISSUES.md) |

## Licenses

- **Everything of our own** is under the BSD 2-Clause License ([LICENSE](LICENSE)): the extension unit, the system
  around the core, the software, the scripts, the tests.
- **The T51 core** derives from the T51 by Daniel Wallner and Andreas Voggeneder: their notice is in
  [LICENSE.T51](LICENSE.T51) and at the top of the generated Verilog. It also applies to the wrapper and the tap patch
  in `arty-vhdl-ref/vhdl/` and to every bitstream.
- **The SDCC patches** (`../toolchain/sdcc-extension-unit/patches/`) are changes to SDCC and stay under the licenses of
  the files they change (GPL 2 or later for the compiler).
- FreeRTOS, lwIP and SDCC are not included; the build scripts fetch what they need.
