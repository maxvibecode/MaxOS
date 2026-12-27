#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Draws the pictures of the USB Maker: assets.py ARTWORK_SOURCE WALLPAPER OUTPUT"""
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter

source, wallpaper, out = sys.argv[1:4]
sys.path.insert(0, source)
import icons_app  # noqa: E402
from icons_ui import ICONS  # noqa: E402

os.makedirs(out, exist_ok=True)


def png(name, svg, size):
    subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size), "-o", f"{out}/{name}.png"], input=svg.encode(), check=True)


png("logo", icons_app.logo(), 184)
for name, icon in {"download": "download", "disc": "disc", "usb": "drive-usb", "warning": "warning", "check": "check"}.items():
    png(name, '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
        + ICONS[icon].lstrip("~").replace("currentColor", "#ffffff") + "</svg>", 96)

base = Image.open(wallpaper).convert("RGB").resize((960, 760), Image.LANCZOS).filter(ImageFilter.GaussianBlur(46))
light = np.asarray(base, dtype=np.float32) / 255 * 0.30 + np.array([10, 13, 28], dtype=np.float32) / 255 * 0.72
light += (np.random.default_rng(2).random((760, 960, 1), dtype=np.float32) - 0.5) / 120  # against banding
Image.fromarray((np.clip(light, 0, 1) * 255).astype(np.uint8)).save(f"{out}/background.png", optimize=True)

sizes = (16, 20, 24, 32, 40, 48, 64, 128, 256)
pictures = []
for size in sizes:
    png("one", icons_app.logo(), size)
    pictures.append(Image.open(f"{out}/one.png").convert("RGBA").copy())
os.remove(f"{out}/one.png")
pictures[-1].save(f"{out}/maker.ico", sizes=[(s, s) for s in sizes], append_images=pictures[:-1])
