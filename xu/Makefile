# Makefile -- powerdrive on the Arty A7-100T (README.md).  `make` alone prints this list.
#   make synth [VARIANT=t51|vhdl-ref]  Vivado batch on arty-<VARIANT>/build/ -> bit/arty-<VARIANT>.bit (10-20 min)
#   make prog [VARIANT=..] [SERIAL=..] load the bitstream into the FPGA (openFPGALoader -b arty_a7_100t, volatile)
#   make detect                        list the JTAG chain (is the Arty's USB plugged in?)
#   make console [TTY=/dev/ttyUSB1]    the T51's serial console: 115200 8N1 on the Arty's FTDI port 1 (picocom)
#   make ping [IP=192.168.77.51]       ping the T51's network stack (lwIP); arp: the debug port's ARP entry
#   make telnet [IP=192.168.77.51]     telnet to the board (port 23: the console / the BASIC)
#   make sw                            fetch FreeRTOS + lwIP and build the image sw/build/image (needs ../toolchain)
#   make load [IMG=file] [JTAG=1]      load an image (default: the one of `make sw`) through the debug port and run it
#   make status [JTAG=1]               the debug port's view: run / halt, PC, cycle count
#   make verify [YOSYS=..]             repeat the equivalence proof of the core against the VHDL (verify/README.md)
#   make fetch-ref                     the reference T51 VHDL for VARIANT=vhdl-ref (pinned upstream commit)
#   make clean                         Vivado's products in arty-*/build/ (the exported inputs stay)
#   VARIANT=t51 (default): the T51 ported to l8, proven equal to the VHDL;  vhdl-ref: the reference VHDL itself
VARIANT ?= t51
V       := arty-$(VARIANT)
BIT     ?= bit/arty-$(VARIANT).bit
IP      ?= 192.168.77.51
DBGIP   ?= 192.168.77.50
SERIAL  ?=
TTY     ?= $(firstword $(wildcard /dev/serial/by-id/*Digilent*$(SERIAL)*if01*) /dev/ttyUSB1)
OFL     ?= openFPGALoader
OFL_ARGS ?= $(if $(SERIAL),--ftdi-serial $(SERIAL))
IMG     ?= sw/build/image/load.json
JTAG    ?=
LINK    := $(if $(JTAG),--jtag,--udp $(DBGIP))
# Vivado: on the PATH, XILINX_VIVADO (its settings64.sh), or where the installer put it (the newest wins)
VIVADO  ?= $(shell command -v vivado 2>/dev/null || \
             ([ -x "$(XILINX_VIVADO)/bin/vivado" ] && echo "$(XILINX_VIVADO)/bin/vivado") || \
             ls -1d /opt/Xilinx/*/Vivado/bin/vivado /tools/Xilinx/*/Vivado/bin/vivado $(HOME)/Xilinx/*/Vivado/bin/vivado \
                    /fast*/xilinx/*/Vivado/bin/vivado 2>/dev/null | sort -V | tail -1)
.PHONY: help synth prog detect console ping arp telnet load status sw verify fetch-ref clean

help:
	@sed -n '2,15p' Makefile

synth:
	@[ "$(VARIANT)" = t51 ] || [ "$(VARIANT)" = vhdl-ref ] || { echo "synth: VARIANT must be t51 or vhdl-ref (t51-debug is planned)"; exit 1; }
	@[ ! -f $(V)/NOT_EXPORTED ] || { echo "synth: $(V) is not in this export:"; cat $(V)/NOT_EXPORTED; exit 1; }
	@[ -s $(V)/build/top.tcl ] || { echo "synth: no $(V)/build/top.tcl"; exit 1; }
	@[ -n "$(VIVADO)" ] || { echo "synth: no Vivado found (PATH, XILINX_VIVADO or VIVADO=/path/to/vivado)"; exit 1; }
	@[ "$(VARIANT)" != vhdl-ref ] || sh scripts/fetch_vhdl_ref.sh
	@echo "== Vivado on $(V)/build (synthesis, MIG IP, place, route: 10-20 minutes, longer on a busy machine; log $(V)/build/top_vivado.log)"
	cd $(V)/build && $(VIVADO) -mode batch -source top.tcl -nojournal -log top_vivado.log > vivado.out 2>&1 || \
	  { grep -m5 '^ERROR\|^CRITICAL' top_vivado.log; exit 1; }
	@mkdir -p bit && cp $(V)/build/top.bit $(BIT)
	@grep -m1 -A2 'WNS(ns)' $(V)/build/top_timing.rpt | tail -1 | awk '{print "== $(BIT) written; WNS " $$1 " ns, failing endpoints " $$3}'

prog:
	@command -v $(OFL) > /dev/null || { echo "prog: no openFPGALoader (apt install openfpgaloader, or build it)"; exit 1; }
	@[ -s $(BIT) ] || { echo "prog: no $(BIT): make synth VARIANT=$(VARIANT) first"; exit 1; }
	@echo "== loading $(BIT) into the Arty (volatile: gone at power-off)"
	$(OFL) -b arty_a7_100t $(OFL_ARGS) $(BIT)
	@echo "== loaded: the console (make console) prints the banner, LD4..LD7 count"

detect:
	@command -v $(OFL) > /dev/null || { echo "detect: no openFPGALoader"; exit 1; }
	$(OFL) -b arty_a7_100t $(OFL_ARGS) --detect

console:
	@[ -c "$(TTY)" ] || { echo "console: no $(TTY): plug in the Arty's USB (FTDI port 1), or TTY=/dev/ttyUSBn"; exit 1; }
	@if command -v picocom > /dev/null; then picocom -b 115200 $(TTY); \
	 elif command -v screen > /dev/null; then screen $(TTY) 115200; \
	 else python3 -m serial.tools.miniterm $(TTY) 115200; fi

ping:
	ping -c 3 -W 1 $(IP)

arp:
	@ip neigh show $(DBGIP); ip neigh show $(IP)
	@command -v arping > /dev/null && arping -c 2 $(DBGIP) || echo "(arping not installed: the entry above is what the kernel has)"

telnet:
	@command -v telnet > /dev/null || { echo "telnet: no telnet client (apt install telnet), or: nc $(IP) 23"; exit 1; }
	telnet $(IP) 23

load:
	@[ -f scripts/pdload.py ] || { echo "load: the debug-port loader (scripts/pdload.py) is not in this export yet (README.md, status)"; exit 1; }
	@[ -s "$(IMG)" ] || { echo "load: no $(IMG): make sw first, or IMG=<Intel HEX or load.json manifest>"; exit 1; }
	python3 scripts/pdload.py $(LINK) load $(IMG) --run $(LOADARGS)

status:
	@[ -f scripts/pdload.py ] || { echo "status: no scripts/pdload.py in this export"; exit 1; }
	python3 scripts/pdload.py $(LINK) status

sw:
	$(MAKE) -C sw fetch
	$(MAKE) -C sw

verify:
	$(MAKE) -C verify verify

fetch-ref:
	sh scripts/fetch_vhdl_ref.sh

clean:
	cd arty-t51/build 2>/dev/null && rm -rf top.bit *.dcp *.rpt top_vivado.log vivado.out top.cache top.hw top.ip_user_files top.runs top.sim top.xpr .Xil ip || true
	cd arty-vhdl-ref/build 2>/dev/null && rm -rf top.bit *.dcp *.rpt top_vivado.log vivado.out top.cache top.hw top.ip_user_files top.runs top.sim top.xpr .Xil ip ref || true
