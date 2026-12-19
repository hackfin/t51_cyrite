#!/bin/sh
# eqv.sh ENTITY GATE_V GATE_TOP K VHDLFILES...
#   Proves the l8 unit (GATE_V, module GATE_TOP) cycle-equivalent to the VHDL entity ENTITY of the reference, with
#   yosys + the ghdl plugin: equiv_make pairs equal-named signals, equiv_simple / equiv_induct -seq K prove them, the
#   state the names do not pair (our decode records ...) is closed by the induction.  Files land in the cwd.
# env:
#   YOSYS    yosys with -m ghdl                 GEN      ghdl generics (-gtristate=0)
#   MAPS     map files `ours theirs`            STRIP    a wrapper's instance prefix to drop on our side (c.)
#   MEMMAP   memory flattening (RAM units)      MIRROR   the VHDL's mirrored IRAMB array: its instance prefix, `-` = none
#   Both sides run with their reset inactive (gold Rst_n = 1, our rst = 0): the proof is from any matched state.
set -e
D=$(cd "$(dirname "$0")" && pwd)
Y=${YOSYS:-yosys}
E=$1; GV=$2; GT=$3; K=$4; shift 4
for f in "$@"; do last=$f; done
RST=""; grep -qiw "rst_n" "$last" && RST="delete -port gold/w:Rst_n; cd gold; connect -set Rst_n 1'b1; cd ..;"
$Y -q -m ghdl -p "ghdl --std=08 -fsynopsys $GEN $* -e $E; proc; setundef -zero; flatten; $MEMMAP opt_clean; rename $E gold;
                  $RST write_json $E.gold.json" > $E.ghdl.log 2>&1 || { tail -3 $E.ghdl.log; exit 1; }
python3 "$D/norm.py" $E.gold.json gold > $E.ren.ys
$Y -q -p "read_verilog -sv $GV; hierarchy -top $GT; proc; flatten; $MEMMAP opt_clean; rename $GT gate;
          delete -port gate/w:rst; cd gate; connect -set rst 1'b0; cd ..; write_json $E.gate.json"
python3 "$D/gmap.py" $E.gate.json gate $MAPS > $E.gren.ys
: > $E.mirror.ys
if [ -n "$MIRROR" ]; then
    MP=${MIRROR#-}; echo "cd equiv" >> $E.mirror.ys
    for i in $(seq 0 $((${MWORDS:-256} - 1))); do echo "equiv_add \\${MP}iramb[$i]_gold \\${MP}irama[$i]_gate" >> $E.mirror.ys; done
    echo "cd .." >> $E.mirror.ys
fi
cat > $E.ys <<EOT
read_json $E.gold.json
read_json $E.gate.json
cd gold
script $E.ren.ys
cd ..
cd gate
script $E.gren.ys
cd ..
opt_clean
async2sync
equiv_make gold gate equiv
hierarchy -top equiv
script $E.mirror.ys
equiv_simple -seq $K
equiv_induct -seq $K
equiv_status -assert
EOT
$Y -p "script $E.ys" > $E.log 2>&1 && r=0 || r=1
grep -E "Of those cells|ERROR" $E.log | tail -2
exit $r
