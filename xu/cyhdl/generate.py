#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026, the powerdrive authors
"""Write the extension unit as VHDL.

    generate.py [-o FILE] [--ddr-base N] [--code-base N] [--hold] [--common FILE.hex]

The package `cyhdl` must be importable (PYTHONPATH).  --hold: the CPU stays in reset until CTRL.RUN is written.
--common: the content of the code RAM, a file as Verilog's $readmemh takes it."""
import argparse
import importlib
import inspect
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True

from cyhdl import ClkSignal, ResetSignal                                # noqa: E402

# the sources import each other relatively: this directory as a package
pkg = sys.modules["xu_src"] = types.ModuleType("xu_src")
pkg.__path__ = [HERE]
M = importlib.import_module("xu_src.xu")


def readmemh(path, size):
    data, at = [0] * size, 0
    with open(path) as f:
        for w in (w for line in f for w in line.split("//")[0].split()):
            if w[0] == "@":
                at = int(w[1:], 16)
            else:
                data[at] = int(w, 16)
                at += 1
    return data


def unit(**par):
    "the block with a fresh signal at every port"
    s = {"clk": ClkSignal(), "rst": ResetSignal(False, True), "m": M.AhbManager(), "cfg": M.AhbSubordinate()}
    for n, p in inspect.signature(M.xu.f).parameters.items():
        if n not in s and p.default is p.empty:
            s[n] = p.annotation()
    return M.xu(**s, **par)


def main():
    num = lambda x: int(x, 0)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", default=os.path.join(HERE, "vhdl", "xu.vhd"))
    ap.add_argument("--ddr-base", type=num, default=0x80000000)
    ap.add_argument("--code-base", type=num, default=0x8F000000)
    ap.add_argument("--hold", action="store_true")
    ap.add_argument("--common")
    a = ap.parse_args()
    from cyhdl.vhdl import Design
    d = Design(unit(DDR_BASE=a.ddr_base, CODE_BASE=a.code_base, RUN_AT_RESET=not a.hold,
                    COMMON=readmemh(a.common, 32768) if a.common else None))
    os.makedirs(os.path.dirname(os.path.abspath(a.o)), exist_ok=True)
    with open(a.o, "w") as f:
        f.write("-- SPDX-License-Identifier: BSD-2-Clause\n-- Copyright (c) 2026, the powerdrive authors\n"
                "-- The extension unit, generated from xu/cyhdl/*.py by generate.py: change those, not this file.\n" + d.text())
    bad = [t for k, t in d.messages() if k == "warning"]
    for t in bad:
        print("warning:", t)
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
