#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Paints the MaxOS wallpapers: wallpapers.py OUTPUT_FOLDER [WIDTH]
Original generated artwork, CC-BY-SA 4.0."""
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image

out = sys.argv[1]
W = int(sys.argv[2]) if len(sys.argv) > 2 else 3840
H = W * 9 // 16


def color(text):
    return np.array([int(text[i:i + 2], 16) / 255 for i in (1, 3, 5)], dtype=np.float32) ** 2.2


def grid():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    return x / W, y / H


def smooth(a, b, v):
    t = np.clip((v - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return a + (b - a) * t[..., None]


def finish(image, name, seed=1):
    rng = np.random.default_rng(seed)
    image = np.clip(image, 0, 1) ** (1 / 2.2)
    image += (rng.random((H, W, 1), dtype=np.float32) - 0.5) / 160  # hides color steps
    Image.fromarray((np.clip(image, 0, 1) * 255 + 0.5).astype(np.uint8)).save(
        f"{out}/{name}.jpg", quality=90, subsampling=0, optimize=True)


def silk(name, base, sheets, glow=None, light=False, seed=3):
    """Folded sheets of colored glass. Each has a bright edge and fades away from it."""
    x, y = grid()
    image = mix(color(base[0]), color(base[1]), smooth(0, 1, y * 0.8 + x * 0.2))
    if glow:
        cx, cy, r, c, amount = glow
        d = np.hypot((x - cx) * 16 / 9, y - cy)
        image = image + color(c) * (np.exp(-(d / r) ** 2) * amount)[..., None]
    rng = np.random.default_rng(seed)
    for i, (c1, c2, height, slope, wave, width, strength) in enumerate(sheets):
        p = rng.random(4) * 6.283
        edge = (height + slope * (x - 0.5) + wave * np.sin(x * 3.1 + p[0]) + wave * 0.45 * np.sin(x * 6.3 + p[1])
                + wave * 0.12 * np.sin(x * 13 + p[2]))
        spread = width * (0.75 + 0.35 * np.sin(x * 2.6 + p[3]))
        d = (y - edge) / spread  # 0 on the edge, 1 where the sheet has faded away
        body = np.where(d > 0, np.exp(-np.clip(d, 0, None) * 2.6), 0) * smooth(-0.004, 0.004, d * spread)
        # a soft fold inside the sheet
        body *= 1 - 0.35 * np.exp(-((d - 0.35) / 0.16) ** 2)
        rim = np.exp(-np.abs(d * spread) / 0.0016) * 0.55 + np.exp(-np.clip(d * spread, 0, None) / 0.018) * 0.32 * (d > 0)
        tint = mix(color(c1), color(c2), smooth(0, 1, x + 0.15 * np.sin(y * 5 + p[1])))
        along = 0.55 + 0.45 * np.sin(x * 4.2 + p[2])
        if light:
            image = mix(image, tint, body * strength)
            image = image + (rim * along * 0.5)[..., None]
        else:
            image = image * (1 - (body * strength * 0.55)[..., None]) + tint * (body * strength)[..., None]
            image = image + tint * (rim * along * 1.1)[..., None]
    vignette = 1 - 0.28 * smooth(0.45, 1.15, np.hypot((x - 0.5) * 1.25, y - 0.5) * 1.35)
    finish(image * (1 if light else vignette[..., None]), name, seed)


def hills(name, sky, sun, ridges, seed=5):
    """Mountains one behind the other in the haze."""
    x, y = grid()
    image = mix(color(sky[0]), color(sky[1]), smooth(0, 0.62, y))
    image = mix(image, np.broadcast_to(color(sky[2]), image.shape), smooth(0.35, 0.8, y))
    cx, cy, r, c = sun
    d = np.hypot((x - cx) * 16 / 9, y - cy)
    image = image + color(c) * (np.exp(-(d / (r * 4)) ** 2) * 0.55 + np.exp(-(d / (r * 1.6)) ** 2) * 0.35)[..., None]
    image = np.maximum(image, color("#fffaf2") * (1 - smooth(r - 0.0015, r + 0.0015, d))[..., None])
    rng = np.random.default_rng(seed)
    stars = rng.random((H // 2, W)) > 0.99994
    image[:H // 2][stars] += 0.35
    for level, (top, rough, c1, c2) in enumerate(ridges):
        line = np.full(W, top, dtype=np.float32)
        t = np.linspace(0, 1, W, dtype=np.float32)
        for octave in range(1, 9):
            f = 2 ** octave * 0.55
            line -= rough * np.sin(t * f * 6.283 + rng.random() * 6.283) / octave ** 1.75 / 2.2
        line = line[None, :]
        inside = smooth(-0.0007, 0.0007, y - line)
        shade = mix(color(c1), color(c2), smooth(0, 0.34, y - line))
        rim = np.exp(-np.clip(y - line, 0, None) / 0.006) * 0.10
        image = mix(image, shade + rim[..., None] * color(c), inside)
    finish(image, name, seed)


def orbs(name, base, balls, seed=7):
    """Glass spheres over a gradient."""
    x, y = grid()
    image = mix(color(base[0]), color(base[1]), smooth(0, 1, x * 0.6 + y * 0.6))
    for cx, cy, r, c1, c2, strength in balls:
        dx, dy = (x - cx) * 16 / 9, y - cy
        d = np.hypot(dx, dy)
        inside = 1 - smooth(r - 0.0015, r + 0.0015, d)
        shadow = np.exp(-(np.hypot(dx - r * 0.12, dy - r * 0.3) / (r * 1.15)) ** 4) * 0.35 * strength
        image = image * (1 - (shadow * (1 - inside))[..., None])
        t = smooth(-1, 1, (dx * 0.5 + dy) / r)
        body = mix(color(c1), color(c2), t)
        rim = np.exp(-np.clip(r - d, 0, None) / (r * 0.05)) * (0.25 + 0.75 * smooth(0.1, -0.9, (dx * 0.4 + dy) / r))
        shine = np.exp(-(np.hypot(dx + r * 0.35, dy + r * 0.45) / (r * 0.42)) ** 2) * 0.30
        image = mix(image, body, inside * strength)
        image = image + ((rim * 0.6 + shine) * inside)[..., None]
    finish(image, name, seed)


JOBS = [
    (silk, dict(name="aurora", base=("#0b1030", "#1a0f38"), glow=(0.72, 0.22, 0.55, "#3b4be0", 0.5), sheets=[
        ("#3a52e8", "#6a3fe0", 0.24, 0.26, 0.085, 0.36, 0.85), ("#2f7df0", "#8a4df0", 0.38, -0.20, 0.10, 0.34, 0.85),
        ("#22b5e8", "#b04df0", 0.55, 0.16, 0.085, 0.32, 0.90), ("#3d5cf5", "#f060b8", 0.70, -0.14, 0.075, 0.32, 0.90),
        ("#2a3fc0", "#7a3fe0", 0.86, 0.10, 0.05, 0.30, 0.90)])),
    (silk, dict(name="dusk", base=("#1c0f2e", "#3a1230"), glow=(0.25, 0.25, 0.55, "#e0603f", 0.45), seed=11, sheets=[
        ("#c0405f", "#6a2f90", 0.26, -0.24, 0.09, 0.36, 0.85), ("#f07a4a", "#b03f80", 0.42, 0.20, 0.09, 0.34, 0.88),
        ("#ffb060", "#e0506a", 0.58, -0.13, 0.08, 0.30, 0.88), ("#e05a6a", "#7a3aa8", 0.74, 0.13, 0.07, 0.32, 0.90),
        ("#8a2f60", "#40206a", 0.88, -0.08, 0.05, 0.30, 0.92)])),
    (silk, dict(name="lagoon", base=("#06181f", "#0a2a33"), glow=(0.7, 0.3, 0.6, "#0f9fa8", 0.42), seed=21, sheets=[
        ("#0f6f86", "#12a08c", 0.24, 0.22, 0.09, 0.36, 0.85), ("#1597b8", "#28c79a", 0.40, -0.18, 0.09, 0.34, 0.86),
        ("#2fd0c8", "#2f7fe0", 0.57, 0.14, 0.08, 0.30, 0.88), ("#12808c", "#54d8a0", 0.72, -0.12, 0.07, 0.32, 0.90),
        ("#0b4a5c", "#0f6f7a", 0.87, 0.08, 0.05, 0.30, 0.92)])),
    (silk, dict(name="graphite", base=("#0f1218", "#1b2029"), glow=(0.7, 0.25, 0.6, "#4a5670", 0.35), seed=31, sheets=[
        ("#39445a", "#2a3142", 0.25, 0.22, 0.09, 0.36, 0.85), ("#566582", "#3a4358", 0.42, -0.18, 0.09, 0.34, 0.85),
        ("#7585a5", "#4a556e", 0.58, 0.13, 0.08, 0.30, 0.85), ("#4a566e", "#2e3648", 0.74, -0.11, 0.07, 0.32, 0.90),
        ("#262d3c", "#1c222e", 0.88, 0.08, 0.05, 0.30, 0.92)])),
    (silk, dict(name="daybreak", base=("#dfe9ff", "#fbeaf2"), light=True, seed=41, sheets=[
        ("#a9c8ff", "#cdbcff", 0.24, 0.22, 0.09, 0.40, 0.85), ("#8fc2ff", "#e2b6f5", 0.41, -0.18, 0.09, 0.36, 0.80),
        ("#9adcf5", "#ffc4dc", 0.58, 0.14, 0.08, 0.34, 0.85), ("#b4c4ff", "#ffd2b8", 0.74, -0.12, 0.07, 0.34, 0.85),
        ("#c9d8ff", "#f3dcff", 0.88, 0.08, 0.05, 0.32, 0.90)])),
    (hills, dict(name="ridge", sky=("#141a45", "#5b4a9a", "#f0a08a"), sun=(0.66, 0.40, 0.052, "#ffb890"), ridges=[
        (0.56, 0.085, "#8f79bd", "#b594bf"), (0.64, 0.080, "#6a5da8", "#8e7ab6"), (0.72, 0.075, "#473f86", "#6a5da0"),
        (0.81, 0.070, "#2a2860", "#413b7a"), (0.91, 0.055, "#14153a", "#1d1e4a")])),
    (hills, dict(name="mist", sky=("#9fc4e8", "#cfe0ef", "#f3efe6"), sun=(0.30, 0.30, 0.040, "#fff0d8"), seed=9, ridges=[
        (0.52, 0.075, "#b3cbdc", "#d4e0e6"), (0.61, 0.080, "#8fb0c6", "#bcd0da"), (0.70, 0.075, "#658da8", "#97b4c4"),
        (0.80, 0.070, "#3f6a86", "#6a93a8"), (0.91, 0.055, "#22485f", "#2f5a72")])),
    (orbs, dict(name="orbit", base=("#101338", "#2a1450"), balls=[
        (0.20, 0.72, 0.30, "#5f8bff", "#2a35b8", 0.92), (0.74, 0.34, 0.38, "#c08bff", "#4a2fd0", 0.92),
        (0.52, 0.80, 0.13, "#ff9ac8", "#b03fa8", 0.95), (0.42, 0.22, 0.09, "#8fe0ff", "#2f7ff0", 0.95),
        (0.92, 0.84, 0.17, "#7fb8ff", "#3a45d8", 0.92)])),
]


def run(job):
    painter, options = job
    painter(**options)
    return options["name"]


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        print(*pool.map(run, JOBS))
