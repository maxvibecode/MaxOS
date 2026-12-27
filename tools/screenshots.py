#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Makes docs/SCREENSHOTS.md and its pictures from what the tests have photographed.

    screenshots.py [PICTURES] [INSTALLATION]

PICTURES is the output folder of tests/pictures.py, INSTALLATION the one of tests/run.py.
"""
import glob
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WIDTH = 1600

# Heading, then for each picture: scenario/name, or run:FILE, and what it shows
PAGES = [
    ("Installing", [
        ("run:1-usb-menu", "The menu of the USB drive"), ("run:2-live-desktop", "The live desktop: try MaxOS or install it"), ("run:3-language", "Language and keyboard"),
        ("run:4-drive", "Which drive, and how"), ("run:5-account", "The first account"), ("run:6-check", "Everything at a glance before it begins"),
        ("run:7-question", "The last question names the drive and what will be lost"), ("run:8-installing", "Installing"), ("run:9-installed", "Installed"),
        ("run:14-restore-points", "The boot menu: going back to an earlier state")]),
    ("The desktop", [
        ("glass/sign-in", "Signing in"), ("glass/desktop", "The desktop"), ("glass/start-menu", "Start menu"), ("glass/search", "Search in the Start menu"),
        ("glass/quick-settings", "Quick settings"), ("glass/notifications", "Messages and calendar"), ("glass/two-windows", "Two windows beside each other"),
        ("glass/snap-menu", "Layouts for windows"), ("glass/task-view", "Task view and desktops"), ("glass/lock-screen", "Lock screen"),
        ("glass/lock-screen-keyboard", "Lock screen with a keyboard, for tablets"), ("glass/switch-user", "Switching between people: whoever was there before stays signed in"), ("glass/power-menu", "Power menu"), ("glass/shortcuts", "All shortcuts"),
        ("glass/emoji", "Emoji"), ("glass/clipboard", "Clipboard history"), ("glass/run", "Run")]),
    ("Apps", [
        ("glass/files", "Files"), ("glass/terminal", "Terminal: Linux, PowerShell and Command Prompt at one prompt"), ("glass/task-manager", "Task Manager"),
        ("glass/task-manager-performance", "Task Manager: performance"), ("glass/app-store", "App Store"), ("glass/app-store-app", "App Store: one app"),
        ("glass/windows-apps", "Windows apps"), ("glass/remote-desktop", "Remote Desktop"), ("glass/calculator", "Calculator"), ("glass/calculator-units", "Calculator: units"),
        ("glass/editor", "Text editor"), ("glass/photos", "Photos"), ("glass/video", "Video player"), ("glass/firefox", "Firefox"), ("glass/file-window", "Saving a file"),
        ("glass/welcome", "Welcome")]),
    ("Settings", [("pages/" + name, about) for name, about in (
        ("display", "Display"), ("sound", "Sound"), ("notifications", "Notifications"), ("power", "Power and battery"), ("performance", "Performance: Lite, Balanced, Full"),
        ("games", "Games"), ("drivers", "Drivers"), ("storage", "Storage"), ("multitasking", "Windows and desktops"), ("about", "About"), ("network", "Network"),
        ("sharing", "Sharing"), ("bluetooth", "Bluetooth"), ("printers", "Printers"), ("mouse", "Mouse and touchpad"), ("keyboard", "Keyboard"), ("shortcuts", "Shortcuts"),
        ("themes", "Themes"), ("wallpaper", "Wallpaper"), ("colors", "Colors and glass"), ("taskbar", "Taskbar"), ("start", "Start menu"), ("fonts", "Fonts, icons and pointers"),
        ("animations", "Animations and sounds"), ("apps", "Installed apps"), ("defaults", "Default apps"), ("startup", "Startup apps"), ("windows", "Windows apps"),
        ("accounts", "Accounts"), ("time", "Date and time"), ("language", "Language and region"), ("accessibility", "Accessibility"), ("update", "Update Center"),
        ("restore", "Restore points"), ("security", "Privacy and security"))]),
    ("Other looks", [
        ("light/maxos-light", "MaxOS Light"), ("light/lagoon", "Lagoon"), ("light/dusk", "Dusk"), ("light/classic-bar", "Classic bar"), ("light/high-contrast", "High contrast"),
        ("lite/desktop", "Lite, without effects: the desktop"), ("lite/files", "Lite: Files and quick settings")]),
]


def main():
    pictures = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "out", "test-pictures")
    installation = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "out", "test", "secureboot")
    target = os.path.join(HERE, "docs", "screenshots")
    os.makedirs(target, exist_ok=True)
    lines = ["# Screenshots", "", "Taken by `tests/pictures.py` and `tests/run.py` in virtual machines without a graphics card.", ""]
    missing, used = [], set()
    for heading, list_ in PAGES:
        lines += [f"## {heading}", ""]
        for source, about in list_:
            if source.startswith("run:"):
                found = glob.glob(f"{installation}/{source[4:]}.png") or glob.glob(f"{installation}/*{source[4:]}*.png")
                name = "install-" + source[4:].lstrip("0123456789-")
            else:
                scenario, name = source.split("/")
                found = glob.glob(f"{pictures}/{scenario}/{scenario}-[0-9]*-{name}.jpg")
                name = f"{scenario}-{name}"
            if not found:
                missing.append(source)
                continue
            with Image.open(sorted(found)[-1]) as picture:
                small = picture.convert("RGB")
                if small.width > WIDTH:
                    small = small.resize((WIDTH, round(small.height * WIDTH / small.width)), Image.Resampling.LANCZOS)
                small.save(f"{target}/{name}.jpg", quality=86, optimize=True, progressive=True)
            used.add(name + ".jpg")
            lines += [f"**{about}**", "", f"![{about}](screenshots/{name}.jpg)", ""]
    with open(os.path.join(HERE, "docs", "SCREENSHOTS.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    print(f"{len(used)} pictures, {sum(os.path.getsize(os.path.join(target, n)) for n in used) / 1e6:.1f} MB")
    if missing:
        print("missing:", ", ".join(missing))
    if old := set(os.listdir(target)) - used:
        print("not used any more:", ", ".join(sorted(old)))


if __name__ == "__main__":
    main()
