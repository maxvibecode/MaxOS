#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Draws the start-up screens: boot.py OUTPUT_FOLDER WALLPAPER
Writes grub-theme/ (the boot menu) and plymouth/ (the start and shutdown screen)."""
import math
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter

import icons_app
from icons_ui import ICONS

out, wallpaper = sys.argv[1:3]
grub, ply = os.path.join(out, "grub-theme"), os.path.join(out, "plymouth")
os.makedirs(os.path.join(grub, "icons"), exist_ok=True)
os.makedirs(ply, exist_ok=True)


def png(path, svg, width, height=None):
    size = ["-w", str(width)] + (["-h", str(height)] if height else [])
    subprocess.run(["rsvg-convert", *size, "-o", path], input=svg.encode(), check=True)


def svg(width, height, body, defs=""):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}"><defs>{defs}</defs>{body}</svg>'


def text(words, size, weight=500, color="#ffffff", opacity=1.0, width=900):
    return svg(width, size * 1.7, f'<text x="{width / 2}" y="{size * 1.2}" font-family="Inter" font-size="{size}" font-weight="{weight}" fill="{color}" opacity="{opacity}" text-anchor="middle">{words}</text>')


# --- The boot menu: a dark, soft version of the wallpaper with the logo on it
base = Image.open(wallpaper).convert("RGB").resize((1920, 1080), Image.LANCZOS)
soft = np.asarray(base.filter(ImageFilter.GaussianBlur(60)), dtype=np.float32) / 255
yy, xx = np.mgrid[0:1080, 0:1920].astype(np.float32)
fall = 1 - 0.55 * np.clip(np.hypot((xx - 960) / 1200, (yy - 480) / 760), 0, 1)
dark = (soft * 0.34 + np.array([6, 8, 20], dtype=np.float32) / 255 * 0.7) * fall[..., None]
dark += (np.random.default_rng(1).random((1080, 1920, 1), dtype=np.float32) - 0.5) / 130  # against banding
Image.fromarray((np.clip(dark, 0, 1) * 255).astype(np.uint8)).save(os.path.join(grub, "background.jpg"), quality=88, progressive=False)

png(os.path.join(grub, "logo.png"), icons_app.logo(), 132)

# What shows for some seconds when an update didn't work and the computer goes back by itself
for name, width, height, scale in (("undo-wide", 1920, 1080, 1.0), ("undo-4x3", 1024, 768, 0.72)):
    whole = Image.open(os.path.join(grub, "background.jpg")).resize((round(height * 16 / 9), height), Image.LANCZOS)
    whole = whole.crop(((whole.width - width) // 2, 0, (whole.width - width) // 2 + width, height)).convert("RGBA")
    y = height * 0.33
    for part, drawing, wide in (("logo", icons_app.logo(), 150), ("title", text("The update did not work here", 40, 650, width=1000), 1000),
                                ("advice", text("MaxOS goes back to the version before by itself. Your files stay as they are.", 24, 450, "#b8c4e6", width=1000), 1000)):
        path = os.path.join(grub, "part.png")
        png(path, drawing, round(wide * scale))
        picture = Image.open(path).convert("RGBA")
        whole.alpha_composite(picture, ((width - picture.width) // 2, round(y)))
        y += picture.height + (44 if part == "logo" else 6) * scale
        os.remove(path)
    whole.convert("RGB").save(os.path.join(grub, name + ".jpg"), quality=86, progressive=False)
png(os.path.join(grub, "name.png"), text("MaxOS", 40, 700, width=300), 300)


def nine(name, box, radius, fill, edge, edge_opacity):
    """The nine pieces GRUB builds a frame from."""
    size = 3 * box
    whole = svg(size, size, f'<rect x="0.5" y="0.5" width="{size - 1}" height="{size - 1}" rx="{radius}" fill="{fill[0]}" fill-opacity="{fill[1]}" stroke="{edge}" stroke-opacity="{edge_opacity}"/>')
    path = os.path.join(grub, name + ".png")
    png(path, whole, size)
    picture = Image.open(path).convert("RGBA")
    os.remove(path)
    for row, letters in enumerate((("nw", "n", "ne"), ("w", "c", "e"), ("sw", "s", "se"))):
        for column, part in enumerate(letters):
            picture.crop((column * box, row * box, (column + 1) * box, (row + 1) * box)).save(os.path.join(grub, f"{name}_{part}.png"))


nine("menu", 18, 17, ("#ffffff", 0.055), "#ffffff", 0.13)
nine("item", 12, 11, ("#7aa2ff", 0.30), "#a9c2ff", 0.42)
nine("plain", 12, 11, ("#ffffff", 0), "#ffffff", 0)
nine("thumb", 2, 3, ("#ffffff", 0.34), "#ffffff", 0)
nine("track", 2, 3, ("#ffffff", 0.05), "#ffffff", 0)
png(os.path.join(grub, "tick.png"), svg(4, 4, '<circle cx="2" cy="2" r="1.9" fill="#9db9ff"/>'), 4)
png(os.path.join(grub, "ring.png"), svg(44, 44, '<circle cx="22" cy="22" r="20" fill="none" stroke="#ffffff" stroke-opacity=".12" stroke-width="3"/>'), 44)

CLASSES = {"maxos": None, "settings": "cpu", "disk": "disk", "windows": "windows-app", "restore": "history", "safe": "shield", "memory": "memory", "linux": "terminal", "macosx": "disk"}
for name, icon in CLASSES.items():
    drawing = icons_app.logo() if icon is None else (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#e6ecff" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
        + ICONS[icon].lstrip("~").replace("currentColor", "#e6ecff") + "</svg>")
    png(os.path.join(grub, "icons", name + ".png"), drawing, 28)

# With Secure Boot on, GRUB may load pictures but no fonts, and its own font is coarse.
# The menu of the USB drive has fixed lines, so there each line is a picture.
drawn = os.path.join(out, "grub-theme-drawn")
os.makedirs(os.path.join(drawn, "icons"), exist_ok=True)
for name, words in {"maxos": "Try or install MaxOS", "safe": "Try or install MaxOS (safe graphics)", "memory": "Load MaxOS into memory (then remove the USB drive)",
                    "settings": "Firmware settings", "disk": "Start the computer from its own disk"}.items():
    line = Image.new("RGBA", (560, 28), (0, 0, 0, 0))
    line.paste(Image.open(os.path.join(grub, "icons", name + ".png")).convert("RGBA"), (0, 0))
    png(os.path.join(drawn, "line.png"), svg(516, 28, f'<text x="0" y="20.5" font-family="Inter" font-size="19" font-weight="500" fill="#e6ecff">{words}</text>'), 516)
    line.paste(Image.open(os.path.join(drawn, "line.png")).convert("RGBA"), (42, 0))
    line.save(os.path.join(drawn, "icons", name + ".png"), optimize=True)
os.remove(os.path.join(drawn, "line.png"))
png(os.path.join(grub, "help.png"), text("Arrow keys choose, Enter starts, E edits", 15, 400, "#8c96b8", width=640), 640)

for family, size in (("Medium", 19), ("Regular", 15)):
    font = f"/usr/share/fonts/opentype/inter/Inter-{family}.otf"
    subprocess.run(["grub-mkfont", "-s", str(size), "-n", "MaxOS " + family, "-o", os.path.join(grub, f"{family.lower()}.pf2"),
                    "-r", "0x20-0x17f,0x2010-0x2026,0x2190-0x2193", font], check=True)

THEME = '''# MaxOS boot menu
title-text: ""
desktop-image: "background.jpg"
desktop-image-scale-method: "crop"
desktop-color: "#070914"
terminal-font: "Unifont Regular 16"
terminal-left: "0"
terminal-top: "0"
terminal-width: "100%"
terminal-height: "100%"
terminal-border: "0"

+ image { left = 50%-66 top = 50%-296 width = 132 height = 132 file = "logo.png" }
+ image { left = 50%-150 top = 50%-172 width = 300 height = 68 file = "name.png" }
+ boot_menu {
	left = 50%-320
	width = 640
	top = 50%-88
	height = 334
	item_font = "MaxOS Medium Regular 19"
	item_color = "#cfd8f0"
	selected_item_font = "MaxOS Medium Regular 19"
	selected_item_color = "#ffffff"
	icon_width = 28
	icon_height = 28
	item_icon_space = 14
	item_height = 28
	item_padding = 8
	item_spacing = 26
	menu_pixmap_style = "menu_*.png"
	item_pixmap_style = "plain_*.png"
	selected_item_pixmap_style = "item_*.png"
	scrollbar = false
}
+ circular_progress {
	id = "__timeout__"
	left = 50%-22
	top = 50%+256
	width = 44
	height = 44
	num_ticks = 40
	start_angle = -64
	center_bitmap = "ring.png"
	tick_bitmap = "tick.png"
}
+ label {
	left = 50%-320
	width = 640
	top = 50%+306
	align = "center"
	font = "MaxOS Regular Regular 15"
	color = "#8c96b8"
	text = "Arrow keys choose, Enter starts, E edits"
}
'''
with open(os.path.join(grub, "theme.txt"), "w", newline="\n") as f:
    f.write(THEME)
with open(os.path.join(drawn, "theme.txt"), "w", newline="\n") as f:
    f.write(THEME[:THEME.index("+ label")].replace("icon_width = 28", "icon_width = 560").replace("item_icon_space = 14", "item_icon_space = 0")
            .replace("left = 50%-320\n	width = 640\n	top", "left = 50%-360\n	width = 720\n	top").replace("height = 334", "height = 308")
            .replace("#cfd8f0", "#00000000").replace('selected_item_color = "#ffffff"', 'selected_item_color = "#00000000"') + '+ image { left = 50%-320 top = 50%+306 width = 640 height = 26 file = "help.png" }\n')
for name in os.listdir(grub):
    if name.endswith((".png", ".jpg")) and not name.startswith(("thumb", "track")):
        shutil.copy(os.path.join(grub, name), drawn)

# --- The start screen
S = 2  # drawn at twice the size, shown smaller on ordinary displays
png(os.path.join(ply, "logo.png"), icons_app.logo(), 150 * S)
FRAMES = 45
for i in range(FRAMES):
    turn = i * 360 / FRAMES
    arc = svg(48, 48, f'<g transform="rotate({turn} 24 24)"><circle cx="24" cy="24" r="19" fill="none" stroke="#fff" stroke-opacity=".10" stroke-width="3.4"/>'
              f'<path d="M24 5a19 19 0 0 1 {19 * math.sin(math.radians(105)):.3f} {19 - 19 * math.cos(math.radians(105)):.3f}" fill="none" stroke="url(#a)" stroke-width="3.4" stroke-linecap="round"/></g>',
              '<linearGradient id="a" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#8fd0ff"/><stop offset="1" stop-color="#a98bff"/></linearGradient>')
    png(os.path.join(ply, f"turn-{i}.png"), arc, 44 * S)
png(os.path.join(ply, "field.png"), svg(420, 52, '<rect x="1" y="1" width="418" height="50" rx="13" fill="#fff" fill-opacity=".07" stroke="#8fb2ff" stroke-opacity=".75" stroke-width="1.6"/>'), 420 * S)
png(os.path.join(ply, "dot.png"), svg(12, 12, '<circle cx="6" cy="6" r="5" fill="#e9eeff"/>'), 12 * S)
png(os.path.join(ply, "lock.png"), '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#cdd6f2" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">' + ICONS["lock"].lstrip("~") + "</svg>", 26 * S)
for name, words, size, weight, opacity in (
        ("ask", "Type your disk password to start MaxOS", 19, 600, .96), ("again", "That was not right. Try again", 19, 600, .96), ("keys", "Press Enter when you are done", 15, 400, .6),
        ("update", "Installing updates. Please keep the computer on", 17, 500, .8), ("restore", "Going back to the earlier state", 17, 500, .8), ("check", "Checking the disk", 17, 500, .8)):
    png(os.path.join(ply, f"text-{name}.png"), text(words, size, weight, "#e9eeff", opacity, 640), 640 * S)
with open(os.path.join(ply, "maxos.plymouth"), "w", newline="\n") as f:
    f.write("[Plymouth Theme]\nName=MaxOS\nDescription=The MaxOS start screen\nModuleName=script\n\n[script]\nImageDir=/usr/share/plymouth/themes/maxos\nScriptFile=/usr/share/plymouth/themes/maxos/maxos.script\n")
with open(os.path.join(ply, "maxos.script"), "w", newline="\n") as f:
    f.write('''# The start, shutdown and disk password screen of MaxOS
Window.SetBackgroundTopColor(0.031, 0.039, 0.090);
Window.SetBackgroundBottomColor(0.020, 0.024, 0.055);

fun picture(name) {
	image = Image(name);
	return image.Scale(Math.Int(image.GetWidth() * global.scale), Math.Int(image.GetHeight() * global.scale));
}
fun centered(image, y) {
	sprite = Sprite(image);
	sprite.SetPosition(Window.GetX() + global.width / 2 - image.GetWidth() / 2, Window.GetY() + y - image.GetHeight() / 2, 10);
	return sprite;
}

# Runs again when the graphics driver takes over with another resolution
fun layout() {
	global.width = Window.GetWidth();
	global.height = Window.GetHeight();
	size = Math.Min(global.width / 1920, global.height / 1080);
	if (size < 0.62) size = 0.62;
	if (size > 2) size = 2;
	global.scale = size / 2;
	global.logo = centered(picture("logo.png"), global.height * 0.42);
	for (i = 0; i < FRAMES; i++) global.turns[i] = picture("turn-" + i + ".png");
	global.turn = centered(global.turns[0], global.height * 0.42 + 400 * global.scale);
	global.turn.SetOpacity(0);
}
layout();

tick = 0;
asking = 0;
fun refresh() {
	if (Window.GetWidth() > 0 && (Window.GetWidth() != global.width || Window.GetHeight() != global.height)) layout();
	global.tick++;
	if (global.asking) { global.turn.SetOpacity(0); return; }
	# A quick start never shows the circle
	if (global.tick > 40) global.turn.SetOpacity(Math.Min(1, (global.tick - 40) / 25));
	global.turn.SetImage(global.turns[Math.Int(global.tick * 0.75) % FRAMES]);
}
Plymouth.SetRefreshFunction(refresh);

# --- Disk password
tries = 0;
fun ask(prompt, bullets) {
	if (!global.asking) {
		global.asking = 1;
		global.tries++;
		y = height * 0.42 + 330 * scale;
		if (global.tries > 1) line = picture("text-again.png"); else line = picture("text-ask.png");
		dialog.title = centered(line, y);
		dialog.field = centered(picture("field.png"), y + 130 * scale);
		dialog.lock = centered(picture("lock.png"), y + 130 * scale);
		dialog.lock.SetX(Window.GetX() + width / 2 - 190 * 2 * scale);
		dialog.lock.SetZ(12);
		dialog.keys = centered(picture("text-keys.png"), y + 240 * scale);
		dialog.dot = picture("dot.png");
		dialog.y = y + 130 * scale;
	}
	for (i = 0; dialog.dots[i]; i++) dialog.dots[i].SetOpacity(0);
	shown = bullets;
	if (shown > 24) shown = 24;
	for (i = 0; i < shown; i++) {
		if (!dialog.dots[i]) dialog.dots[i] = Sprite(dialog.dot);
		dialog.dots[i].SetPosition(Window.GetX() + width / 2 - 150 * 2 * scale + i * 30 * scale, Window.GetY() + dialog.y - dialog.dot.GetHeight() / 2, 12);
		dialog.dots[i].SetOpacity(1);
	}
	global.dialog = dialog;
}
Plymouth.SetDisplayPasswordFunction(ask);
fun normal() {
	if (!global.asking) return;
	global.asking = 0;
	for (i = 0; global.dialog.dots[i]; i++) global.dialog.dots[i].SetOpacity(0);
	global.dialog = NULL;
}
Plymouth.SetDisplayNormalFunction(normal);

# --- Messages. There are no fonts this early, so each known message is a picture:
#     plymouth display-message --text=maxos:update
fun message(text) {
	name = NULL;
	if (text == "maxos:update") name = "text-update.png";
	if (text == "maxos:restore") name = "text-restore.png";
	if (text == "maxos:check") name = "text-check.png";
	if (name) global.note = centered(picture(name), height * 0.42 + 520 * scale); else global.note = NULL;
}
Plymouth.SetMessageFunction(message);
fun hide(text) { global.note = NULL; }
Plymouth.SetHideMessageFunction(hide);
'''.replace("FRAMES", str(FRAMES)))
