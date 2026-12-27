#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Checks that the reader for Windows files understands the engine's own programs."""
import glob
import os
import sys

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here + "/../files")
sys.dont_write_bytecode = True
import maxos_pe as pe  # noqa: E402

engine = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "../engine/usr/lib/x86_64-linux-gnu/wine")
seen = icons = wrong = 0
for path in glob.glob(engine + "/*-windows/*.exe"):
    program = pe.Program(path)
    bits = 64 if "/x86_64-windows/" in path else 32
    seen += 1
    if program.bits != bits or program.driver or program.installer() not in (None, "other"):
        wrong += 1
        print("wrong:", path, program.bits, program.installer())
    program.version()
    program.imports()
    ico = program.icon()
    if ico:
        width, data = pe.best_picture(ico)
        icons += 1
        if data[:4] != b"\x89PNG" or not 16 <= width <= 256:
            wrong += 1
            print("wrong icon:", path)
print(f"{seen} programs, {icons} icons, {wrong} wrong")
sys.exit(wrong > 0 or seen < 50 or icons < 5)
