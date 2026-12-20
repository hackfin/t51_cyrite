# make vhdl       xu.py ... -> vhdl/xu.vhd (needs the Python package cyhdl: CYHDL=/path/to/its/src)
# make verify     all checks against the Verilog unit: verify/Makefile.  Only the proof: make -C verify prove-equivalent
CYHDL ?=
export PYTHONPATH := $(CYHDL):$(PYTHONPATH)
.PHONY: vhdl verify clean
vhdl: vhdl/xu.vhd
vhdl/xu.vhd: $(wildcard *.py)
	python3 generate.py -o $@
verify:
	$(MAKE) -C verify all
clean:
	$(MAKE) -C verify clean
