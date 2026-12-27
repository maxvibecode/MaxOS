#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Draws the MaxOS pointers: cursors.py OUTPUT_FOLDER
Needs rsvg-convert and xcursorgen. Original artwork, CC-BY-SA 4.0."""
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

out = sys.argv[1]
SIZES = [24, 32, 48, 64, 96]
FRAMES = 24

ARROW = "M8.200 5.600c-.9-.9-2.400-.2-2.400 1.100v17.600c0 1.400 1.600 2.100 2.600 1.200l3.900-3.600 2.800 6.100c.4.800 1.300 1.200 2.100.8l1.400-.6c.8-.4 1.200-1.300.8-2.100l-2.800-6h5.200c1.400 0 2.100-1.700 1.100-2.700z"
HAND = ("M13 6.200a2 2 0 014 0v8.300l.300-1.200a1.900 1.900 0 013.700.300l.100 1.400a1.800 1.800 0 013.300.700l.100 1.200a1.700 1.700 0 013 1.100v3.500c0 4.700-2.800 7.700-7.200 7.700h-1.500"
        "c-2.700 0-4.700-1.100-6.200-3.200l-4.300-6.200a2 2 0 013.200-2.400l1.500 1.700z")
OPEN = ("M10.800 9.200a1.800 1.800 0 013.500-.3l.7 3.800V6.900a1.800 1.800 0 013.600 0v5.800l.8-4a1.800 1.800 0 013.500.700l-.6 4.600 1.300-2.400a1.700 1.700 0 013 1.500l-2.700 8.700"
        "c-1 3.700-3.200 5.700-6.600 5.700h-1c-2.800 0-4.600-1.200-6-3.500l-3.200-5.300a1.900 1.900 0 013-2.300l1.700 1.700z")
CLOSED = ("M10.800 13a1.800 1.800 0 013.400-.800 1.800 1.800 0 013.500-.500 1.800 1.800 0 013.400.600 1.700 1.700 0 013.200.900l.200 4.300c0 5.300-2.700 8.500-7 8.500h-1c-2.900 0-4.600-1.200-6-3.500"
          "l-1.700-3.300c-.8-1.700.1-3.700 2-4.200z")


def shape(d, transform=""):
    t = f' transform="{transform}"' if transform else ""
    return (f'<path d="{d}"{t} fill="none" stroke="#000" stroke-opacity=".16" stroke-width="3.600" stroke-linejoin="round" transform-origin="0 0"/>'
            f'<path d="{d}"{t} fill="FILL" stroke="EDGE" stroke-width="1.500" stroke-linejoin="round"/>')


def lines(d, width=2.1):
    return (f'<path d="{d}" fill="none" stroke="EDGE" stroke-width="{width + 2.4}" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<path d="{d}" fill="none" stroke="FILL" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>')


def ring(cx, cy, r, frame, width=3):
    length = 2 * 3.14159 * r
    turn = 360 * frame / FRAMES
    return (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="EDGE" stroke-opacity=".55" stroke-width="{width + 1.600}"/>'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="FILL" stroke-opacity=".35" stroke-width="{width}"/>'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#7aa2ff" stroke-width="{width}" stroke-linecap="round" '
            f'stroke-dasharray="{length * .3} {length}" transform="rotate({turn} {cx} {cy})"/>')


def badge(content, color="#5b7cff"):
    return f'<circle cx="24" cy="24.500" r="5.300" fill="{color}" stroke="EDGE" stroke-width="1"/><g fill="none" stroke="#fff" stroke-width="1.700" stroke-linecap="round" stroke-linejoin="round">{content}</g>'


DOUBLE = "M16 6v20M16 5l-4 4.300M16 5l4 4.300M16 27l-4-4.300M16 27l4-4.300"


def double(angle, bar=False):
    extra = f'<g transform="rotate({angle} 16 16)">'
    body = lines(DOUBLE, 2.2)
    if bar:
        body = lines("M9 16h14", 2.2) + lines("M16 6v6M16 5l-3.500 3.800M16 5l3.500 3.800M16 26v-6M16 27l-3.500-3.800M16 27l3.500-3.800", 2.2)
    return extra + body + "</g>"


# name: (picture or function of the frame, hot spot, other names)
CURSORS = {
    "default": (shape(ARROW), (6, 5), "left_ptr arrow top_left_arrow size_all_dummy"),
    "pointer": (shape(HAND, "translate(-2 0)"), (13, 5), "hand1 hand2 pointing_hand e29285e634086352946a0e7090d73106 9d800788f1b08800ae810202380a0822"),
    "text": (lines("M12 6.500c2 0 3.300.600 4 1.800.7-1.200 2-1.800 4-1.800M12 25.500c2 0 3.300-.600 4-1.800.7 1.200 2 1.800 4 1.800M16 8.300v15.400", 1.700), (16, 16), "xterm ibeam"),
    "vertical-text": ('<g transform="rotate(90 16 16)">' + lines("M12 6.500c2 0 3.300.600 4 1.800.7-1.200 2-1.800 4-1.800M12 25.500c2 0 3.300-.600 4-1.800.7 1.200 2 1.800 4 1.800M16 8.300v15.400", 1.700) + "</g>", (16, 16), ""),
    "wait": (lambda f: ring(16, 16, 9.500, f, 3.400), (16, 16), "watch"),
    "progress": (lambda f: shape(ARROW) + ring(24.500, 9, 4.700, f, 2.300), (6, 5), "left_ptr_watch half-busy 00000000000000020006000e7e9ffc3f 08e8e1c95fe2fc01f976f1e063a24ccd"),
    "help": (shape(ARROW) + badge('<path d="M22.300 23.200a1.700 1.700 0 112.700 1.400c-.6.400-1 .7-1 1.300M24 27.700h.01"/>'), (6, 5), "question_arrow whats_this left_ptr_help"),
    "copy": (shape(ARROW) + badge('<path d="M24 22v5M21.500 24.500h5"/>', "#2fa66f"), (6, 5), "dnd-copy 1081e37283d90000800003c07f3ef6bf 6407b0e94181790501fd1e167b474872"),
    "alias": (shape(ARROW) + badge('<path d="M22.200 26.700c0-2.300 1.200-3.300 3.300-3.300M24.200 21.900l1.700 1.500-1.700 1.600"/>'), (6, 5), "link dnd-link 3085a0e285430894940527032f8b26df 640fb0e74195791501fd1ed57b41487f"),
    "no-drop": (shape(ARROW) + badge('<path d="M22 22.500l4 4M26 22.500l-4 4"/>', "#e0506a"), (6, 5), "dnd-no-drop"),
    "context-menu": (shape(ARROW) + badge('<path d="M21.800 22.800h4.400M21.800 24.700h4.400M21.800 26.600h2.500"/>'), (6, 5), ""),
    "not-allowed": ('<circle cx="16" cy="16" r="9" fill="none" stroke="EDGE" stroke-width="5"/><path d="M9.700 9.700l12.600 12.600" stroke="EDGE" stroke-width="5"/>'
                    '<circle cx="16" cy="16" r="9" fill="none" stroke="#ff5f74" stroke-width="2.800"/><path d="M9.700 9.700l12.600 12.600" stroke="#ff5f74" stroke-width="2.800"/>', (16, 16), "crossed_circle forbidden circle 03b6e0fcb3499374a867c041f52298f0"),
    "crosshair": (lines("M16 5v8M16 19v8M5 16h8M19 16h8", 1.700), (16, 16), "cross tcross cross_reverse diamond_cross"),
    "cell": (lines("M16 6v20M6 16h20", 3), (16, 16), "plus"),
    "grab": (shape(OPEN, "translate(-1 0)"), (16, 14), "openhand fleur_open"),
    "grabbing": (shape(CLOSED, "translate(-1 -1)"), (16, 15), "closedhand dnd-none dnd-move 4498f0e0c1937ffe01fd06f973665830 9081237383d90e509aa00f00170e968f"),
    "move": (lines("M16 5v22M5 16h22M16 5l-3 3.200M16 5l3 3.200M16 27l-3-3.200M16 27l3-3.200M5 16l3.200-3M5 16l3.200 3M27 16l-3.200-3M27 16l-3.200 3", 2), (16, 16), "fleur all-scroll size_all"),
    "ns-resize": (double(0), (16, 16), "n-resize s-resize top_side bottom_side sb_v_double_arrow v_double_arrow size_ver double_arrow 00008160000006810000408080010102"),
    "ew-resize": (double(90), (16, 16), "e-resize w-resize left_side right_side sb_h_double_arrow h_double_arrow size_hor 028006030e0e7ebffc7f7070c0600140"),
    "nwse-resize": (double(-45), (16, 16), "nw-resize se-resize top_left_corner bottom_right_corner size_fdiag bd_double_arrow lr_angle c7088f0f3e6c8088236ef8e1e3e70000"),
    "nesw-resize": (double(45), (16, 16), "ne-resize sw-resize top_right_corner bottom_left_corner size_bdiag fd_double_arrow ur_angle fcf1c3c7cd4491d801f1e1c78f100000"),
    "row-resize": (double(0, True), (16, 16), "split_v 2870a09082c103050810ffdffffe0204"),
    "col-resize": (double(90, True), (16, 16), "split_h 14fef782d02440884392942c11205230"),
    "zoom-in": (lines("M14 21.500a7.500 7.500 0 110-15 7.500 7.500 0 010 15zM19.500 19.500L26 26M14 10.800v6.400M10.800 14h6.400", 2), (14, 14), ""),
    "zoom-out": (lines("M14 21.500a7.500 7.500 0 110-15 7.500 7.500 0 010 15zM19.500 19.500L26 26M10.800 14h6.400", 2), (14, 14), ""),
    "pencil": (lines("M7 25l1.300-5L21 7.300a2 2 0 012.800 0l.9.900a2 2 0 010 2.800L12 23.700z", 1.800), (7, 25), "draft_small"),
}
THEMES = {"MaxOS": ("#ffffff", "#1b2030", "MaxOS pointers"), "MaxOS-Dark": ("#1b2030", "#ffffff", "MaxOS pointers, dark")}


def render(job):
    svg, size, png = job
    subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size), "-o", png], input=svg.encode(), check=True)


with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(16) as pool:
    jobs, configs = [], []
    for theme, (fill, edge, comment) in THEMES.items():
        folder = os.path.join(out, theme, "cursors")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(out, theme, "cursor.theme"), "w") as f:
            f.write(f"[Icon Theme]\nName={theme}\nComment={comment}\nInherits=Adwaita\n")
        if theme != "MaxOS":  # the icon theme has its own index file
            with open(os.path.join(out, theme, "index.theme"), "w") as f:
                f.write(f"[Icon Theme]\nName={comment}\nComment={comment}\n")
        for name, (picture, hot, others) in CURSORS.items():
            config = ""
            moving = callable(picture)
            for size in SIZES[:4] if moving else SIZES:
                for frame in range(FRAMES if moving else 1):
                    body = picture(frame) if moving else picture
                    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">' + body + "</svg>").replace("FILL", fill).replace("EDGE", edge)
                    # Pointers fill three quarters of their picture, so draw a little larger
                    pixels = round(size * 4 / 3)
                    png = f"{tmp}/{theme}-{name}-{size}-{frame}.png"
                    jobs.append((svg, pixels, png))
                    config += f"{size} {round(hot[0] * pixels / 32)} {round(hot[1] * pixels / 32)} {png}" + (" 40\n" if moving else "\n")
            configs.append((os.path.join(folder, name), config))
            for other in others.split():
                link = os.path.join(folder, other)
                if not os.path.lexists(link):
                    os.symlink(name, link)
    list(pool.map(render, jobs))
    for path, config in configs:
        subprocess.run(["xcursorgen", "-", path], input=config.encode(), check=True)
