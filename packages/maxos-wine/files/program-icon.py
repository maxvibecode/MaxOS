#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Draws program.ico, the icon of Windows programs that bring none. Not part of the build:

  python3 program-icon.py MAXOS_ICON.svg     (org.maxos.App.svg of maxos-artwork)

The small sizes are a plain window on whole pixels, the large ones the MaxOS icon."""
import io
import subprocess
import sys

from PIL import Image


def png(svg, n):
    return Image.open(io.BytesIO(subprocess.run(["rsvg-convert", "-w", str(n), "-h", str(n)], input=svg, capture_output=True, check=True).stdout)).convert("RGBA")


def small(n):
    side, top, bar, corner = max(1, round(n / 16)), max(1, round(n / 10)), max(3, round(n * 0.22)), n * 0.2
    w, h = n - 2 * side, n - 2 * top
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}">
<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8fa2d4"/><stop offset="1" stop-color="#5a6da3"/></linearGradient>
<clipPath id="c"><rect x="{side}" y="{top}" width="{w}" height="{h}" rx="{corner}"/></clipPath></defs>
<g clip-path="url(#c)"><rect x="{side}" y="{top}" width="{w}" height="{h}" fill="url(#g)"/><rect x="{side}" y="{top}" width="{w}" height="{bar}" fill="#e8edfb"/></g></svg>""".encode()


sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
with open(sys.argv[1], "rb") as f:
    big = f.read()
pictures = {n: png(small(n) if n < 40 else big, n) for n in sizes}
pictures[256].save(__file__.replace("program-icon.py", "program.ico"), sizes=[(n, n) for n in sizes], append_images=[pictures[n] for n in sizes[:-1]], bitmap_format="bmp")
