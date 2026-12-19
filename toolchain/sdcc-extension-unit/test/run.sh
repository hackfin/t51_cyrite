#!/bin/sh
# run.sh [SDCC] [BUILD] - compile every c/t_*.c with sdcc -mt51 and run it in t51sim_seg.py
HERE=$(cd "$(dirname "$0")" && pwd)
SDCC=${1:-$HERE/../../install/bin/sdcc}
B=${2:-$HERE/../../build/sdcc-test}
mkdir -p "$B"
SDCC=$(cd "$(dirname "$SDCC")" && pwd)/$(basename "$SDCC")
pass=0; fail=0
for c in "$HERE"/c/t_*.c; do
  case "$(basename "$c" .c)" in *_[0-9]*) continue;; esac
  n=$(basename "$c" .c)
  extra=""; [ -f "$HERE/c/$n.flags" ] && extra=$(cat "$HERE/c/$n.flags")
  # extra modules c/<test>_*.c (e.g. one per code bank: #pragma codeseg BANKn)
  rels=""
  for m in "$HERE"/c/${n}_*.c; do
    [ -f "$m" ] || continue
    mn=$(basename "$m" .c)
    (cd "$B" && "$SDCC" -mt51 -c "$m" -o "$mn.rel" >> "$n.log" 2>&1) || true
    rels="$rels $mn.rel"
  done
  if ! (cd "$B" && "$SDCC" -mt51 $extra "$c" $rels -o "$n.ihx" > "$n.log" 2>&1); then
    echo "BUILD-FAIL $n"; sed -n 1,10p "$B/$n.log"; fail=$((fail+1)); continue
  fi
  out=$(python3 "$HERE/t51sim_seg.py" "$B/$n.ihx" --max 3000000 2>&1)
  if echo "$out" | grep -q "^PASS" && echo "$out" | grep -q "exit=0 "; then
    echo "PASS $n  $(echo "$out" | grep -o 'clocks=[0-9]*')"; pass=$((pass+1))
  else
    echo "FAIL $n"; echo "$out" | tail -5; fail=$((fail+1))
  fi
done
echo "passed $pass failed $fail"
[ $fail = 0 ]
