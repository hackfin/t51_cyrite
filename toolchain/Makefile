# toolchain/ -- sdcc -mt51, the C compiler for the T51 with the extension unit; README.md
#
#   make             SDCC 4.4.0 + sdcc-extension-unit/patches, into opt/sdcc, commands in bin/
#   make test        the C tests on the simulator, and a session of the source debugger sdcdb
#   make clean       build/ ;  make distclean: also bin/ opt/
#
# Knobs: JOBS=n  SDCC_TARBALL=/path/sdcc-src-4.4.0.tar.bz2 (else fetched).  Nothing needs root.
TOP  := $(patsubst %/,%,$(dir $(abspath $(lastword $(MAKEFILE_LIST)))))
BIN  := $(TOP)/bin
JOBS ?= $(shell nproc 2>/dev/null || echo 4)
EXT  := $(TOP)/sdcc-extension-unit
export SDCC_TARBALL
.PHONY: all test clean distclean
all: $(BIN)/sdcc
$(BIN)/sdcc: $(wildcard $(EXT)/patches/*.patch) $(EXT)/build-sdcc.sh
	BUILD=$(TOP)/build/sdcc PREFIX=$(TOP)/opt/sdcc sh $(EXT)/build-sdcc.sh --jobs $(JOBS)
	mkdir -p $(BIN)
	for f in $(TOP)/opt/sdcc/bin/*; do ln -sfn ../opt/sdcc/bin/$$(basename $$f) $(BIN)/$$(basename $$f); done
	$(BIN)/sdcc -mt51 -v
test: $(BIN)/sdcc
	sh $(EXT)/test/run.sh $(BIN)/sdcc $(TOP)/build/sdcc-test
	python3 $(EXT)/test/sdcdb/run_sdcdb.py --bin $(TOP)/opt/sdcc/bin --build $(TOP)/build/sdcdb-test
clean:
	rm -rf $(TOP)/build
distclean: clean
	rm -rf $(BIN) $(TOP)/opt
