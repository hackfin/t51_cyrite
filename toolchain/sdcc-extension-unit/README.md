# sdcc-extension-unit: `sdcc -mt51`

A new SDCC port, `-mt51`, for the T51 behind the XU (extension unit). It is a patch series against the
**SDCC 4.4.0** release (`sdcc-src-4.4.0.tar.bz2`, sha256
`ae8c12165eb17680dff44b328d8879996306b7241efa3a83b2e3b2d2f7906a75`), derived from the ds390 backend with its own
port structure like ds400's. The stock ports (`-mmcs51`, `-mds390`, `-mds400`) are not changed. `sdcc -v` reports
`4.4.0-t51`; the predefined macro is `__SDCC_t51`; the runtime library is `device/lib/t51`.

| path | content |
|---|---|
| `patches/0001-port-t51.patch` | the port: target registration, `PORT` struct, options |
| `patches/0002-t51-runtime.patch` | `device/lib/t51`: startup, banked call trampoline, the `DIV AB` replacement, library build |
| `patches/0003-t51-codegen.patch` | code generation: segment registers instead of DPX, 16-bit calls + CBANK, ISR segment save |
| `patches/0004-t51-frontend-pointers.patch` | 4-byte far / generic pointers `{off16, seg16}` |
| `patches/0005-sdcc-bitint-float-cast.patch` | a fix for all ports of 4.4.0: `_BitInt` operands in float conversions (internal compiler error) |
| `patches/0006-t51-sdcdb.patch` | SDCC's source debugger `sdcdb` for this target |
| `patches/0007-t51-codegen-fixes.patch` | wrong-code fixes, found with random programs, SDCC's regression suite and the board |
| `build-sdcc.sh` | fetch (or `SDCC_TARBALL=`), verify the checksum, apply `patches/`, configure the 8051 family only, build, install |
| `test/` | `-mt51` C tests (`c/t_*.c`) run in `t51sim_seg.py`, a T51 + segment-register simulator; `run.sh SDCC BUILD`; `test/sdcdb/`: a scripted debugger session |
| `tools/pdsim51.py` | the target the debugger talks to: the simulator, on 127.0.0.1 |

Build it through `../Makefile` (`make`, installs into `../opt/sdcc`, links into `../bin`), or alone:

```sh
PREFIX=$PWD/../opt/sdcc BUILD=$PWD/../build/sdcc sh build-sdcc.sh --jobs 8
sh test/run.sh ../opt/sdcc/bin/sdcc ../build/sdcc-test
```

What the compiler makes of the extension unit: [../doc/abi-t51.md](../doc/abi-t51.md).
