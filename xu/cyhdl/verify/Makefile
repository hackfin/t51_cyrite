# Is the generated unit (../vhdl/xu.vhd) the same as the Verilog one?  xu_extension-unit_branch.v is an unchanged copy of xu/unit/xu.v
# of the branch extension-unit.
#
#   make prove-equivalent   the proof, for ../vhdl/xu.vhd as it is here.  Needs GHDL, yosys, Python 3
# The others generate variants and need the Python package cyhdl too (CYHDL=/path/to/its/src); the simulations need Icarus Verilog:
#   make prove-parameters   the proof for two more sets of parameters
#   make check-vhdl         ../vhdl/xu.vhd is what ../*.py gives
#   make lockstep           both units with their memories, random inputs
#   make mutants            broken variants, each must make the proof fail
#   make example            the example system of the Verilog unit; from the branch extension-unit, or REF=/path/to/a/checkout of it
#   make check-copy         the copy is still equal to the one in that branch
#   make all                everything
CYHDL  ?=
REFREV ?= $(firstword $(shell git for-each-ref --format='%(refname)' refs/heads/extension-unit 'refs/remotes/*/extension-unit'))
REF    ?= build/ref
export PYTHONPATH := $(CYHDL):$(PYTHONPATH)
B    := build
PY   := python3
GEN  := $(PY) ../generate.py
SRC  := $(wildcard ../*.py)
XU   := xu_extension-unit_branch.v
X    := $(REF)/xu/unit
.PHONY: all prove-equivalent prove-parameters check-vhdl lockstep mutants example check-copy clean
prove-equivalent:
	$(PY) prove.py $(XU) ../vhdl/xu.vhd --work $(B)/p1
all: prove-equivalent prove-parameters check-vhdl check-copy lockstep example mutants

# the CPU held at reset; other base addresses
prove-parameters:
	$(GEN) --hold -o $(B)/p2/xu.vhd
	$(PY) prove.py $(XU) $(B)/p2/xu.vhd --work $(B)/p2 --par RUN_AT_RESET=1\'b0
	$(GEN) --ddr-base 0x10000000 --code-base 0x7FFFC000 -o $(B)/p3/xu.vhd
	$(PY) prove.py $(XU) $(B)/p3/xu.vhd --work $(B)/p3 --par DDR_BASE=32\'h10000000 --par CODE_BASE=32\'h7FFFC000

check-vhdl:
	$(GEN) -o $(B)/now.vhd
	cmp $(B)/now.vhd ../vhdl/xu.vhd

ifeq ($(REF),build/ref)
$(X)/xu.v:
	@test -n "$(REFREV)" || { echo "no branch extension-unit here: fetch it, or set REF=/path/to/a/checkout"; exit 1; }
	mkdir -p $(REF)
	git -C $$(git rev-parse --show-toplevel) archive $(REFREV) xu/unit xu/verify/rtl/t51.v | tar x -C $(REF)
	touch $@
endif
check-copy: $(X)/xu.v
	cmp $(X)/xu.v $(XU)

# the generated unit as Verilog for the simulator: module xu_gen
define gen
$(B)/$(1).v: $(SRC) Makefile $(3)
	mkdir -p $(B)/$(1)
	$(GEN) $(2) -o $(B)/$(1)/xu.vhd
	cd $(B)/$(1) && ghdl -a --std=08 xu.vhd && ghdl --synth --std=08 --out=verilog xu > xu.v 2> synth.log
	sed -E 's/^module xu$$$$/module xu_gen/; s/^( *|module )xu_(bus|cfg|fetch|ahb_slave)\b/\1gen_\2/' $(B)/$(1)/xu.v > $$@
	grep -q '^module xu_gen' $$@
endef
DEMO := $(X)/example/demo_common.hex
$(eval $(call gen,gen_run,--common $(B)/random.hex,$(B)/random.hex))
$(eval $(call gen,gen_hold,--hold))
$(eval $(call gen,ex_run,--code-base 0x80080000 --common $(DEMO),$(X)/xu.v))
$(eval $(call gen,ex_hold,--code-base 0x80080000 --hold))
$(B)/random.hex:
	mkdir -p $(B)
	$(PY) -c 'import random; random.seed(1); [print("%02x" % random.randrange(256)) for _ in range(32768)]' > $@

lockstep: $(B)/gen_run.v $(B)/gen_hold.v
	iverilog -g2012 -s tb -P tb.COMMON_HEX='"$(B)/random.hex"' -o $(B)/l1.vvp lockstep.v $(XU) $(B)/gen_run.v
	iverilog -g2012 -s tb -P tb.RUN_AT_RESET=0 -o $(B)/l2.vvp lockstep.v $(XU) $(B)/gen_hold.v
	vvp -n $(B)/l1.vvp > $(B)/l1.out; cat $(B)/l1.out; grep -q ^PASS $(B)/l1.out
	vvp -n $(B)/l2.vvp > $(B)/l2.out; cat $(B)/l2.out; grep -q ^PASS $(B)/l2.out

# the generated unit in the place of the Verilog one: expected "SD1RCWBT ok" and PASS, twice
T51 := $(REF)/xu/verify/rtl/t51.v
example: $(B)/ex_run.v $(B)/ex_hold.v $(X)/xu.v
	iverilog -g2012 -s tb -o $(B)/e1.vvp $(X)/example/system.v wrap.v $(B)/ex_run.v $(T51)
	iverilog -g2012 -s tb -P tb.LOADER=1 -o $(B)/e2.vvp $(X)/example/system.v wrap.v $(B)/ex_hold.v $(T51)
	cd $(X)/example && vvp -n $(abspath $(B)/e1.vvp) > $(abspath $(B)/e1.out); cat $(abspath $(B)/e1.out); grep -q ^PASS $(abspath $(B)/e1.out)
	cd $(X)/example && vvp -n $(abspath $(B)/e2.vvp) > $(abspath $(B)/e2.out); cat $(abspath $(B)/e2.out); grep -q ^PASS $(abspath $(B)/e2.out)

mutants:
	$(PY) mutants.py $(XU)
clean:
	rm -rf build
