#!/bin/sh
# rstcheck.sh ENTITY GATE_V GATE_TOP VHDLFILES...   (in the unit's build dir after eqv.sh: uses its rename scripts)
set -e
D=$(cd "$(dirname "$0")" && pwd); Y=${YOSYS:-yosys}
E=$1; GV=$2; GT=$3; shift 3
for f in "$@"; do last=$f; done
if grep -qiw "rst_n" "$last"; then GR="sim -clock Clk -resetn Rst_n -n 1 -w gold"; else GR=""; fi
$Y -q -m ghdl -p "ghdl --std=08 -fsynopsys $GEN $* -e $E; proc; flatten; $MEMMAP opt_clean; rename $E gold; write_json $E.rgold.json" > $E.rghdl.log 2>&1 || { tail -5 $E.rghdl.log; exit 1; }
$Y -q -p "read_verilog -sv $GV; hierarchy -top $GT; proc; flatten; $MEMMAP opt_clean; rename $GT gate; sim -clock clk -reset rst -n 1 -w gate; write_json $E.rgate.json" > $E.rgate.log 2>&1 || { tail -5 $E.rgate.log; exit 1; }
python3 "$D/rstcheck.py" $E.rgold.json $E.rgate.json $E.ren.ys $E.gren.ys
