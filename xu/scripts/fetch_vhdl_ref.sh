#!/bin/sh
# fetch_vhdl_ref.sh -- the reference T51 VHDL for VARIANT=vhdl-ref, fetched, not vendored: github.com/hackfin/t51_cyrite
# at the pinned commit, its rtl/vhdl/T51.vhd patched with the two observation taps the XU reads (vhdl/t51_taps.patch:
# XMOVX_Ri <= Inst(1), XDPS <= next_DPS; nothing else changes), plus our wrapper vhdl/t51_ref_wrap.vhd.
# Writes arty-vhdl-ref/build/ref/<file> for every read_vhdl line of arty-vhdl-ref/build/top.tcl.
#
#   scripts/fetch_vhdl_ref.sh [REF_DIR]      REF_DIR: a local clone to take instead of REF_URL
set -e
HERE=$(cd "$(dirname "$0")/.." && pwd)
V=$HERE/arty-vhdl-ref
REF_URL=${REF_URL:-https://github.com/hackfin/t51_cyrite.git}
REF_COMMIT=${REF_COMMIT:-85f0575cf478854bcf974dad9b64db239224b42a}
SRC=${1:-$REF_DIR}
[ -f "$V/build/top.tcl" ] || { echo "fetch_vhdl_ref: $V/build/top.tcl missing (variant not exported)" >&2; exit 1; }
D=$V/build/ref
mkdir -p "$D"
if [ ! -d "$D/upstream/.git" ] || [ "$(git -C "$D/upstream" rev-parse HEAD)" != "$REF_COMMIT" ]; then
  rm -rf "$D/upstream"
  git clone --quiet "${SRC:-$REF_URL}" "$D/upstream"
  git -C "$D/upstream" checkout --quiet "$REF_COMMIT"
fi
echo "vhdl-ref: $(git -C "$D/upstream" log -1 --format='%h %ad %s' --date=short)"
for f in T51_Pack.vhd T51_ALU.vhd T51_MD.vhd T51_RAM.vhd; do cp "$D/upstream/rtl/vhdl/$f" "$D/$f"; done
patch -s -o "$D/T51.vhd" "$D/upstream/rtl/vhdl/T51.vhd" "$V/vhdl/t51_taps.patch"
cp "$V/vhdl/t51_ref_wrap.vhd" "$D/"
miss=0
for f in $(cat "$V/vhdl/files.txt"); do [ -f "$V/build/ref/$f" ] || { echo "fetch_vhdl_ref: missing ref/$f" >&2; miss=1; }; done
[ $miss = 0 ] && echo "vhdl-ref: $(wc -l < "$V/vhdl/files.txt") VHDL files in arty-vhdl-ref/build/ref/"
exit $miss
