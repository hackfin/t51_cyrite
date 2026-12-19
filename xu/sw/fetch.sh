#!/bin/sh
# fetch.sh -- third-party sources, pinned, NOT vendored: FreeRTOS-Kernel and lwIP into third_party/ (gitignored).
# A local clone can serve as a cache: FETCH_CACHE=/path/with/{frt,lwip} (git clones) ./fetch.sh
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
TP=$HERE/third_party
FREERTOS_URL=https://github.com/FreeRTOS/FreeRTOS-Kernel.git
FREERTOS_REV=c47de1b                       # main 2026-11-30
LWIP_URL=https://git.savannah.nongnu.org/git/lwip.git
LWIP_REV=af676ca                           # master 2026-12-04
mkdir -p "$TP"
get() { # name url rev cachename
  d=$TP/$1
  if [ -d "$d/.git" ] && [ "$(git -C "$d" rev-parse --short=7 HEAD)" = "$3" ]; then echo "$1 @ $3 ok"; return; fi
  rm -rf "$d"
  src=$2
  [ -n "$FETCH_CACHE" ] && [ -d "$FETCH_CACHE/$4/.git" ] && src=$FETCH_CACHE/$4
  git clone -q "$src" "$d"
  git -C "$d" checkout -q "$3"
  echo "$1 @ $3 from $src"
}
get FreeRTOS-Kernel $FREERTOS_URL $FREERTOS_REV frt
get lwip $LWIP_URL $LWIP_REV lwip
