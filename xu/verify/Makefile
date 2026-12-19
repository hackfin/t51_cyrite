# make -C xu/verify -- proves the generated Verilog in rtl/ cycle-equivalent to the T51's VHDL in ../../rtl/vhdl, with yosys and
# its ghdl plugin (equiv_make, equiv_simple, equiv_induct: scripts/eqv.sh).  README.md says what is compared.
#
#   make -j4 verify    all units: PASS = no unproven cell, and the same reset state (scripts/rstcheck.sh)
#   make core2         one unit: md alu ram core core2 port tc01 tc2 uart ref-wrap
#   make t51           rtl/t51.v itself, the core with its full 256-byte RAM (hours; not part of verify)
#   make summary       the result lines of the last run
#   YOSYS=/path/to/yosys    a yosys that loads the ghdl plugin (`yosys -m ghdl`)
YOSYS ?= yosys
B     ?= build
HERE  := $(abspath .)
V     := $(abspath ../../rtl/vhdl)
REF   := $(abspath ../arty-vhdl-ref/vhdl)
EQV   := YOSYS=$(YOSYS) $(HERE)/scripts/eqv.sh
RST   := YOSYS=$(YOSYS) $(HERE)/scripts/rstcheck.sh
M     := $(HERE)/map
UNITS := md alu ram core core2 port tc01 tc2 uart ref-wrap
.PHONY: verify summary clean tools t51 $(UNITS)
verify: $(UNITS)
	@$(MAKE) --no-print-directory summary
	@! for u in $(UNITS); do grep -q '^PASS' $(B)/$$u/result || echo $$u; done | grep .

summary:
	@for u in $(UNITS); do printf '%-9s' $$u; head -1 $(B)/$$u/result 2>/dev/null || echo "not run"; done

tools:
	@$(YOSYS) -q -m ghdl -p 'help ghdl' > /dev/null 2>&1 || { echo "verify: '$(YOSYS) -m ghdl' does not work: yosys with the ghdl plugin is needed (the OSS CAD Suite has it); YOSYS=/path/to/yosys"; exit 1; }

VF = $(addprefix $(V)/,$(1))
# unit, Verilog, its top, VHDL entity, induction depth, VHDL files, environment
define unit
$(1): tools
	@mkdir -p $(B)/$(1)
	@cd $(B)/$(1) && ( export $(7); $(EQV) $(4) $(HERE)/rtl/$(2) $(3) $(5) $(6) > eqv.txt 2>&1; e=$$$$?; \
	    $(RST) $(4) $(HERE)/rtl/$(2) $(3) $(6) > rst.txt 2>&1; r=$$$$?; \
	    if [ $$$$e = 0 ] && [ $$$$r = 0 ]; then v=PASS; else v=FAIL; fi; \
	    echo "$$$$v `tail -1 eqv.txt` | `head -1 rst.txt`" > result ; printf '%-9s' $(1); cat result; grep -q '^PASS' result )
endef
FLAT  := MEMMAP="memory -nomap; memory_map;"
COREV := $(call VF,T51_Pack.vhd T51_ALU.vhd T51_MD.vhd T51_RAM.vhd T51.vhd)
COREM := $(M)/t51_core.map $(M)/t51_ram.map $(M)/t51_md.map
CORE  := $(FLAT) STRIP=c. MIRROR=ram.
$(eval $(call unit,md,t51_md.v,t51_md,T51_MD,4,$(call VF,T51_Pack.vhd T51_MD.vhd),MAPS=$(M)/t51_md.map))
$(eval $(call unit,alu,t51_alu.v,t51_alu,T51_ALU,4,$(call VF,T51_Pack.vhd T51_MD.vhd T51_ALU.vhd),MAPS=$(M)/t51_md.map))
$(eval $(call unit,ram,t51_ram.v,t51_ram_top,T51_RAM,3,$(call VF,T51_Pack.vhd T51_RAM.vhd),$(FLAT) STRIP=ram. MIRROR=- MAPS=$(M)/t51_ram.map))
# the core with a 16-byte RAM (RAMAddressWidth 4): its logic does not depend on the size, and unit ram proves all 256 bytes
$(eval $(call unit,core,t51_core_ram16.v,t51,T51,4,$(COREV),GEN="-gtristate=0 -gRAMAddressWidth=4" MWORDS=16 $(CORE) MAPS="$(COREM)"))
# core2: with the second data pointer (SecondDPTR 1), as in this system
$(eval $(call unit,core2,t51_core2_ram16.v,t51,T51,4,$(COREV),GEN="-gtristate=0 -gRAMAddressWidth=4 -gSecondDPTR=1" MWORDS=16 $(CORE) MAPS="$(COREM) $(M)/t51_core_d2.map"))
$(eval $(call unit,t51,t51.v,t51,T51,4,$(COREV),GEN="-gtristate=0 -gSecondDPTR=1" $(CORE) MAPS="$(COREM) $(M)/t51_core_d2.map"))
$(eval $(call unit,port,t51_port.v,t51_port,T51_Port,4,$(call VF,T51_Pack.vhd T51_Port.vhd),GEN=-gtristate=0 MAPS=$(M)/t51_port.map))
$(eval $(call unit,tc01,t51_tc01.v,t51_tc01,T51_TC01,4,$(call VF,T51_Pack.vhd T51_TC01.vhd),GEN=-gtristate=0 MAPS=$(M)/t51_tc01.map))
$(eval $(call unit,tc2,t51_tc2.v,t51_tc2,T51_TC2,4,$(call VF,T51_Pack.vhd T51_TC2.vhd),GEN=-gtristate=0 MAPS=$(M)/t51_tc2.map))
$(eval $(call unit,uart,t51_uart.v,t51_uart,T51_UART,4,$(call VF,T51_Pack.vhd T51_UART.vhd),GEN=-gtristate=0 MAPS=$(M)/t51_uart.map))
# ref-wrap: the original T51.vhd with the two extra outputs of the variant vhdl-ref, behind its wrapper, against our core
$(B)/refp/T51.vhd: $(V)/T51.vhd $(REF)/t51_taps.patch
	@mkdir -p $(@D)
	@patch -s -o $@ $^
ref-wrap: $(B)/refp/T51.vhd
$(eval $(call unit,ref-wrap,t51_core2_taps_ram16.v,t51x,t51_ref_wrap,4,$(call VF,T51_Pack.vhd T51_ALU.vhd T51_MD.vhd T51_RAM.vhd) $(abspath $(B)/refp/T51.vhd) $(REF)/t51_ref_wrap.vhd,GEN=-gAW=4 MWORDS=16 $(CORE) GSTRIP=c. MAPS="$(COREM) $(M)/t51_core_d2.map"))

clean:
	rm -rf $(B)
