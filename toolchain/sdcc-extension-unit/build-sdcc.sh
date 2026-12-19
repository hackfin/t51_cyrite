#!/bin/sh
# build-sdcc.sh - build "sdcc -mt51": pristine SDCC 4.4.0 + patches/*.patch
#
#   sdcc/build-sdcc.sh [--jobs N]
#
# Environment:
#   SDCC_TARBALL  path of sdcc-src-4.4.0.tar.bz2 (else downloaded into $BUILD/dl)
#   BUILD         build directory        (default: <toolchain>/build/sdcc)
#   PREFIX        install directory      (default: <toolchain>/install)
#
# The result is a normal SDCC install: stock ports (mcs51, ds390, ds400, TININative)
# keep working; -mt51 is added. "sdcc -v" reports 4.4.0-t51.
# sdcdb, the source debugger, is built too: sdcdb -mt51 with tools/pdsim51.py.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
TC=$(dirname "$HERE")
BUILD=${BUILD:-$TC/build/sdcc}
PREFIX=${PREFIX:-$TC/install}
JOBS=$(nproc 2>/dev/null || echo 4)
[ "$1" = "--jobs" ] && JOBS=$2
SHA=ae8c12165eb17680dff44b328d8879996306b7241efa3a83b2e3b2d2f7906a75
URL=https://sourceforge.net/projects/sdcc/files/sdcc/4.4.0/sdcc-src-4.4.0.tar.bz2/download

mkdir -p "$BUILD"
if [ -z "$SDCC_TARBALL" ]; then
  SDCC_TARBALL=$BUILD/dl/sdcc-src-4.4.0.tar.bz2
  if [ ! -f "$SDCC_TARBALL" ]; then
    mkdir -p "$BUILD/dl"
    echo "fetching $URL"
    curl -L -o "$SDCC_TARBALL.part" "$URL"
    mv "$SDCC_TARBALL.part" "$SDCC_TARBALL"
  fi
fi
echo "$SHA  $SDCC_TARBALL" | sha256sum -c - >/dev/null || { echo "sha256 mismatch: $SDCC_TARBALL" >&2; exit 1; }

# fresh source tree with the patch series
rm -rf "$BUILD/src" "$BUILD/obj"
mkdir -p "$BUILD/src" "$BUILD/obj"
tar xjf "$SDCC_TARBALL" -C "$BUILD/src"
SRC=$BUILD/src/sdcc-4.4.0
for p in "$HERE"/patches/*.patch; do
  echo "applying $(basename "$p")"
  patch -d "$SRC" -p1 -s < "$p"
done

# only the 8051 family is built: mcs51, ds390, ds400, TININative, t51
cd "$BUILD/obj"
"$SRC/configure" --prefix="$PREFIX" \
  --disable-z80-port --disable-z180-port --disable-r2k-port --disable-r2ka-port \
  --disable-r3ka-port --disable-sm83-port --disable-tlcs90-port --disable-ez80_z80-port \
  --disable-z80n-port --disable-r800-port --disable-pic14-port --disable-pic16-port \
  --disable-hc08-port --disable-s08-port --disable-stm8-port --disable-pdk13-port \
  --disable-pdk14-port --disable-pdk15-port --disable-mos6502-port --disable-mos65c02-port \
  --disable-ucsim --disable-non-free > configure.log 2>&1 \
  || { tail -20 configure.log; exit 1; }
make -j"$JOBS" > make.log 2>&1 || { grep -n -i "error" make.log | head -20; exit 1; }
make install > install.log 2>&1 || { tail -20 install.log; exit 1; }
# the top Makefile builds sdcdb only together with ucsim
make -C debugger/mcs51 install > sdcdb.log 2>&1 || { tail -20 sdcdb.log; exit 1; }
mkdir -p "$PREFIX"; echo "*" > "$PREFIX/.gitignore"
"$PREFIX/bin/sdcc" -mt51 -v
