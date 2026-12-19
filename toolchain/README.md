# The C compiler: `sdcc -mt51`

[sdcc-extension-unit/](sdcc-extension-unit/) is a patch series that gives SDCC 4.4.0 a new target: the T51 of this repository with the
extension unit of [../xu/](../xu/) beside it. Pointers have 32 bits, code goes into banks, and every function is reentrant.
What a program sees is in [doc/abi-t51.md](doc/abi-t51.md).

```sh
make                    # fetch SDCC 4.4.0, patch, build, install below this directory (about 5 minutes)
make test               # C programs, compiled and run on a simulator of the T51 with the extension unit
export PATH=$PWD/bin:$PATH
```

Needed: gcc, g++, make, bison, flex, libboost-dev, texinfo, zlib, curl, bzip2, and Python 3.10 for the tests. Nothing needs root:
`bin/` has the commands, `opt/` the installation, `build/` the sources and objects. `SDCC_TARBALL=/path/sdcc-src-4.4.0.tar.bz2`
uses a local copy of the source. SDCC's other targets (`-mmcs51`, `-mds390`, ...) keep working.

## Licenses

The patches change SDCC and stay under the licenses of the files they change, GPL 2 or later for the compiler. Our scripts and
tests are BSD 2-Clause ([LICENSE](LICENSE)).
