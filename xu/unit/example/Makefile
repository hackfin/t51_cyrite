# make         simulate the example system with demo.a51 (Icarus Verilog); expected: "SD1RCWBT ok" and PASS
# make hex     assemble demo.a51 again (needs ../../../toolchain)
BIN  ?= ../../../toolchain/bin
SRCS := system.v ../xu.v ../../verify/rtl/t51.v
# the second run starts with an empty, held unit and loads the program through the control port
run: demo.vvp
	vvp -n demo.vvp | tee demo.out
	@grep -q '^PASS' demo.out
	iverilog -g2012 -s tb -P tb.LOADER=1 -o demo_cfg.vvp $(SRCS)
	vvp -n demo_cfg.vvp | tee demo.out
	@grep -q '^PASS' demo.out
demo.vvp: $(SRCS) demo_common.hex demo_bank1.hex
	iverilog -g2012 -s tb -o $@ $(SRCS)
hex: demo.a51 ihx2hex.py
	$(BIN)/sdas8051 -plosgff demo.rel demo.a51
	$(BIN)/sdld -i demo.ihx demo.rel > /dev/null
	python3 ihx2hex.py demo.ihx demo_common.hex demo_bank1.hex
clean:
	rm -f demo.vvp demo_cfg.vvp demo.vcd demo.out demo.rel demo.ihx demo.lst demo.sym demo.rst demo.map demo.mem
.PHONY: run hex clean
