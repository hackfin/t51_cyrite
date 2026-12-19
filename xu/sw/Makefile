# powerdrive software image, t51 mode: FreeRTOS + lwIP + telnet + the BASIC calculator, built with
# toolchain 2 (`sdcc -mt51`, toolchain/doc/abi-t51.md).  Self-contained: third-party sources are fetched (./fetch.sh,
# pinned revisions) into third_party/, nothing of them is changed; T51 specifics live in port/ and drv/.
#
#   make fetch      FreeRTOS-Kernel + lwIP into third_party/ (FETCH_CACHE=dir to clone from local copies)
#   make            compile (-S) -> bank (tools/bankstub.py) -> assemble -> link -> pack
#   make sizes      code per bank, data
#   make test       simulation witness (sim/run_test.py): boot, telnet session, calculator checks
#   make DEBUG=1 [test]   the same image compiled with --debug in build/debug, with powerdrive.cdb for
#                   `sdcdb -mt51 build/debug/powerdrive` (toolchain/sdcc/README.md)
#
# Banking: tools/bankstub.py, not the compiler's __banked: that needs the keyword on every declaration, and FreeRTOS
# and lwIP have none (-mt51 ignores --model-huge, which would make it the default).  The tool places functions into
# banks on the assembler sources; cross-bank calls and function pointers go through 11-byte stubs in the common area.
# Memory placement: config/t51sw.h (stacks, heap, BASIC program) + XSTACK_SEG below.
# Own code here (port/, drv/, app/, tools/, sim/) is offered under the BSD-2-Clause licence; FreeRTOS (MIT)
# and lwIP (BSD-3) keep theirs.

MODE       ?= t51
TOOLCHAIN  ?= ../../toolchain/opt/sdcc
SDCC       ?= $(TOOLCHAIN)/bin/sdcc
SDCCBIN    := $(dir $(SDCC))
SDAS       ?= $(SDCCBIN)sdas8051
SDLD       ?= $(SDCCBIN)sdld
SDCCLIB    ?= $(SDCCBIN)../share/sdcc/lib/t51
PYTHON     ?= python3
DEBUG      ?= 0
B          ?= build$(if $(filter 1,$(DEBUG)),/debug)
DBG        := $(filter 1,$(DEBUG))

XSTACK_SEG := 0x100                     # = MAIN_XSTACK_LIN >> 12 (config/t51sw.h):
#                                                      # main()'s external stack, before the scheduler
BANK_SIZE  ?= 0x7F00
NBANKS_MAX ?= 48

FRT := third_party/FreeRTOS-Kernel
LW  := third_party/lwip/src

INC := -Iconfig -Iport/freertos -Iport/lwip -Idrv -Iapp -I$(FRT)/include -I$(LW)/include
CFLAGS := -m$(MODE) --xstack-seg $(XSTACK_SEG) $(INC) $(if $(DBG),--debug) $(EXTRA_CFLAGS)

# common area (32 KB incl. the library helpers): interrupt entries + the port, the XU channel, the list
# primitives (hot), the startup.  Everything else is banked, including SDCC's float library (rebuilt from
# its sources next to the calculator, so its calls stay inside one bank).
LIBSRC  ?= $(SDCCBIN)../share/sdcc/lib/src
LIBF    := _fsadd _fssub _fsmul _fsdiv _fseq _fslt _fsneq _fs2schar _fs2uchar _fs2sint _fs2uint _fs2slong \
	_fs2ulong _schar2fs _uchar2fs _sint2fs _uint2fs _slong2fs _ulong2fs fabsf frexpf ldexpf expf logf log10f \
	sqrtf sinf cosf sincosf tanf tancotf atanf floorf
COMMON_SRCS := app/main.c port/freertos/port.c drv/xu.c $(FRT)/list.c
BANKED_SRCS := app/basic.c app/calc.c $(foreach f,$(LIBF),$(LIBSRC)/$(f).c) drv/con.c $(FRT)/tasks.c $(FRT)/queue.c $(FRT)/portable/MemMang/heap_5.c \
	$(LW)/core/init.c $(LW)/core/def.c $(LW)/core/inet_chksum.c $(LW)/core/ip.c $(LW)/core/mem.c \
	$(LW)/core/memp.c $(LW)/core/netif.c $(LW)/core/pbuf.c $(LW)/core/tcp.c $(LW)/core/tcp_in.c \
	$(LW)/core/tcp_out.c $(LW)/core/timeouts.c $(LW)/core/udp.c $(LW)/core/ipv4/dhcp.c \
	$(LW)/core/ipv4/etharp.c $(LW)/core/ipv4/icmp.c $(LW)/core/ipv4/ip4.c $(LW)/core/ipv4/ip4_addr.c \
	$(LW)/netif/ethernet.c $(LW)/api/tcpip.c port/lwip/sys_arch.c \
	drv/emac.c drv/netif_emac.c app/net.c app/telnetd.c

name = $(basename $(notdir $(1)))
COMMON_ASM := $(foreach f,$(COMMON_SRCS),$(B)/s/$(call name,$(f)).asm)
BANKED_ASM := $(foreach f,$(BANKED_SRCS),$(B)/s/$(call name,$(f)).asm)
ALL_NAMES  := $(foreach f,$(COMMON_SRCS) $(BANKED_SRCS),$(call name,$(f))) bankstubs
RELS       := $(foreach n,$(ALL_NAMES),$(B)/b/$(n).rel)
LIBS       := libt51 libsdcc libint liblong libfloat liblonglong

.PHONY: all fetch sizes test hot clean
all: $(B)/image/load.json

fetch:
	./fetch.sh

# the compiler is a prerequisite: objects of two calling conventions must not be mixed
define compile_rule
$(B)/s/$(call name,$(1)).asm: $(1) $(SDCC) $(wildcard config/*.h port/freertos/*.h port/lwip/arch/*.h drv/*.h app/*.h)
	@mkdir -p $(B)/s
	$(SDCC) $(CFLAGS) -S $(1) -o $$@ 2> $(B)/s/$(call name,$(1)).log || { cat $(B)/s/$(call name,$(1)).log; exit 1; }
endef
$(foreach f,$(COMMON_SRCS) $(BANKED_SRCS),$(eval $(call compile_rule,$(f))))

$(B)/b/.placed: $(COMMON_ASM) $(BANKED_ASM) tools/bankstub.py $(wildcard config/hot.txt)
	@mkdir -p $(B)/b
	$(PYTHON) tools/bankstub.py --out $(B)/b --sdas $(SDAS) --bank-size $(BANK_SIZE) --report $(B)/placement.json --hot config/hot.txt \
	  --common $(COMMON_ASM) --banked $(BANKED_ASM)
	$(if $(DBG),cp $(B)/s/*.adb $(B)/b/ && touch $(B)/b/bankstubs.adb)
	@touch $@

$(B)/b/%.rel: $(B)/b/.placed
	$(SDAS) -plosgff$(if $(DBG),y) -o $@ $(B)/b/$*.asm

$(B)/powerdrive.lk: $(B)/b/.placed
	$(PYTHON) tools/mklk.py --out $@ --ihx $(B)/powerdrive.ihx --libdir $(SDCCLIB) --placement $(B)/placement.json \
	  $(if $(DBG),--debug) --libs $(LIBS) --rels $(RELS)

$(B)/powerdrive.ihx: $(RELS) $(B)/powerdrive.lk
	$(SDLD) -f $(B)/powerdrive.lk > $(B)/link.log 2>&1 || { cat $(B)/link.log; exit 1; }
	@grep -i -E 'undefined|error' $(B)/link.log | grep -v 'Bad checksum' && exit 1 || true   # (a false message of -y)

$(B)/image/load.json: $(B)/powerdrive.ihx tools/pack.py
	$(PYTHON) tools/pack.py --ihx $< --map $(B)/powerdrive.map --out $(B)/image

sizes: $(B)/image/load.json
	@cat $(B)/image/sizes.txt

test: $(B)/image/load.json
	$(PYTHON) sim/run_test.py --ihx $(B)/powerdrive.ihx --map $(B)/powerdrive.map

# the functions for the zero-wait common area, from a profile of the image built without the list
hot:
	rm -f config/hot.txt && $(MAKE) all
	$(PYTHON) sim/run_test.py --ihx $(B)/powerdrive.ihx --map $(B)/powerdrive.map --placement $(B)/placement.json \
	  --profile 10 --hot-out config/hot.txt
	$(MAKE) all

clean:
	rm -rf $(B)
