#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Takes a picture of every main screen of an installed MaxOS, for docs/screenshots.

    pictures.py DISK [SCENARIO...] [--out DIR] [--jobs N]

DISK is an installed MaxOS (tests/idle.py and tests/run.py --keep leave one). It isn't changed. A screen that
can't be shown is reported, and the others go on. The pictures of the installer come from tests/run.py.
Needs /dev/kvm, tesseract and ffmpeg.
"""
import json
import os
import subprocess
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from person import WORK, Person, main  # noqa: E402
from run import PASSWORD, Failed  # noqa: E402
from vm import VMError, wait  # noqa: E402

LETTER = """Dear Kim,

thank you for the pictures of the lake. We are coming on the 14th, by train, and bring the
big tent along. Could you ask Robin about the boat?

Until soon
Alex
"""
SHEET = "month,rent,food,travel\\nJanuary,820,310,45\\nFebruary,820,295,120\\nMarch,820,330,60\\n"


class Pictures(Person):
    """Somebody who shows MaxOS around"""
    SCENARIOS = {
        "glass": {"about": "The desktop and the apps with all effects"},
        "light": {"about": "Light and other themes"},
        "lite": {"about": "Without effects, as weak computers get it"},
        "pages": {"about": "Every page of Settings"},
    }

    def machine(self):
        return {"memory": 4096, "cpus": 4, "display": (1920, 1080)}

    def take(self, name, pause=1.2):
        """A picture as JPEG, small enough for a web page"""
        wait(pause)
        self.pictures += 1
        path = f"{WORK}/{self.name}/shot.png"
        self.vm.screenshot(path)
        with Image.open(path) as picture:
            picture.convert("RGB").save(f"{self.out}/{self.name}-{self.pictures:02}-{name}.jpg", quality=90, optimize=True)

    def scene(self, name, *steps, pause=1.2, close=True):
        """One screen. A step is something to call, or a text to wait for."""
        try:
            for step in steps:
                if isinstance(step, str):
                    self.sees(step, 25)
                else:
                    step()
            self.take(name, pause)
            self.check(name, True)
        except (Failed, VMError) as problem:
            self.take(name + "-FAILED", 0)
            self.check(name, False, str(problem)[:300])
        if close:
            self.vm.key("alt-f4" if close == "window" else "esc")
            wait(0.7)

    def do(self, action):
        return lambda: self.user(f"maxos-shell do '{action}'")

    def key(self, keys, pause=0.6):
        def pressed():
            self.vm.key(keys)
            wait(pause)
        return pressed

    def typed(self, text, pause=0.6):
        def pressed():
            self.vm.type(text)
            wait(pause)
        return pressed

    def furnish(self):
        """Files and settings like somebody has them who works with the computer"""
        film = f"{WORK}/{self.name}/The lake.mp4"
        self.vm.pull("/usr/share/maxos/wallpapers/" + self.sh("ls /usr/share/maxos/wallpapers | grep -v '[.]json' | sed -n 2p"), f"{WORK}/{self.name}/lake")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", f"{WORK}/{self.name}/lake", "-f", "lavfi", "-i", "sine=frequency=220", "-t", "40", "-vf",
                        "scale=2200:-2,crop=1280:720:x='200+t*8':y=120", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-c:a", "aac", film], check=True)
        self.vm.push(film, "/home/alex/film.mp4")
        self.sh(f"""cd /home/alex; mkdir -p Documents Pictures/Lake Videos Music Projects/garden
            mv film.mp4 'Videos/The lake.mp4'
            n=1; for f in /usr/share/maxos/wallpapers/*; do case $f in *.json) ;; *) cp "$f" "Pictures/Lake/Day $n.${{f##*.}}"; n=$((n + 1));; esac; done
            printf '%s' '{LETTER}' > 'Documents/Letter to Kim.txt'; printf '{SHEET}' > 'Documents/Money 2026.csv'
            printf '# Garden\\n\\n- [x] order seeds\\n- [ ] repair the fence\\n' > Projects/garden/plan.md; printf '#!/bin/sh\\necho watering\\n' > Projects/garden/water.sh
            chown -R alex: /home/alex""")

    def profile(self, name):
        self.sh(f"mkdir -p /home/alex/.config/maxos; echo '{json.dumps({'profile': name})}' > /home/alex/.config/maxos/settings.json; chown -R alex: /home/alex/.config")
        self.sh("systemctl restart maxos-login")
        self.sign_in_screen()
        wait(1.5)

    # --- the screens ---
    def glass(self):
        self.furnish()
        self.profile("full")
        self.scene("sign-in", close=False)
        self.sign_in()
        wait(2)
        self.vm.move(1900, 480)  # nothing lights up there
        self.scene("desktop", close=False)
        self.scene("start-menu", self.do("start"))
        self.scene("search", self.do("start"), self.typed("disp", 1.2))
        self.scene("quick-settings", self.do("quick"))
        self.user("notify-send -a Calendar -i org.maxos.Welcome 'Train to the lake' 'Tomorrow at 9:12, platform 4'; notify-send -a Files -i org.maxos.Files 'Copying is done' '248 pictures in Pictures/Lake'")
        self.scene("notifications", self.do("center"), pause=2)
        self.scene("shortcuts", self.do("keys"))
        self.scene("emoji", self.do("emoji"))
        self.user("printf 'Platform 4, 9:12' | wl-copy > /dev/null 2>&1; sleep 0.4; printf 'https://www.debian.org' | wl-copy > /dev/null 2>&1")
        self.scene("clipboard", self.do("clipboard"))
        self.scene("run", self.do("run"), self.typed("notepad"))
        self.scene("power-menu", self.do("power"))

        self.scene("files", self.do("openfile:/home/alex/Pictures/Lake"), "Day", close="window")
        self.scene("terminal", self.do("open:org.maxos.Terminal"), lambda: wait(2), self.typed("clear\n"), self.typed("ls Projects/garden\n"), self.typed("dir C:\\Users\\alex\\Documents\n", 1.5),
                   self.typed("Get-Process | Sort-Object WS -Descending | Select-Object -First 4\n", 4), self.typed("ipconfig\n", 1.5), close="window")
        self.scene("editor", self.do("openfile:/home/alex/Documents/Letter to Kim.txt"), "Dear", close="window")
        self.scene("photos", self.do("openfile:/home/alex/Pictures/Lake/" + self.user("ls ~/Pictures/Lake | sed -n 3p")), pause=3, close="window")
        self.scene("video", self.do("openfile:/home/alex/Videos/The lake.mp4"), lambda: wait(3), lambda: self.vm.move(960, 900), pause=0.8, close="window")
        self.scene("calculator", self.do("open:org.maxos.Calculator"), lambda: wait(1), self.typed("1280*0.19"), close="window")
        self.scene("calculator-units", self.do("open:org.maxos.Calculator"), lambda: wait(1), lambda: self.press("Units"), self.typed("42"), close="window")
        self.scene("firefox", self.do("open:firefox-esr"), pause=9, close=False)
        self.scene("file-window", self.key("ctrl-s", 3), pause=1.5)
        self.vm.key("alt-f4")
        wait(0.7)
        self.scene("task-manager", self.do("open:org.maxos.TaskManager"), pause=4, close=False)
        self.scene("task-manager-performance", lambda: self.press("Performance"), pause=6, close="window")
        self.scene("app-store", self.do("open:org.maxos.Store"), "Popular", pause=7, close=False)
        self.scene("app-store-app", lambda: self.press("Find an app"), self.typed("inkscape\n"), "Results for", lambda: self.press("Inkscape", 30), pause=8, close="window")
        for page in ("themes", "colors", "update", "performance", "display", "sharing", "network", "drivers", "games", "restore", "accessibility", "accounts"):
            self.scene("settings-" + page, self.do("settings:" + page), pause=2.5, close=False)
        self.vm.key("alt-f4")
        wait(0.7)
        self.scene("windows-apps", self.do("open:org.maxos.WindowsApps"), pause=2.5, close="window")
        self.scene("remote-desktop", self.do("open:org.maxos.RemoteDesktop"), pause=2, close="window")
        self.scene("welcome", self.do("open:org.maxos.Welcome"), pause=2, close="window")

        # Several windows: snapped, their previews, all of them at once
        self.scene("two-windows", self.do("openfile:/home/alex/Documents"), lambda: wait(2), self.key("meta_l-left", 1.5), self.key("esc"), self.do("openfile:/home/alex/Documents/Letter to Kim.txt"),
                   lambda: wait(2), self.key("meta_l-right", 1.5), self.key("esc"), close=False)
        self.scene("snap-menu", self.do("snap"))
        self.scene("task-view", self.do("open:org.maxos.Calculator"), lambda: wait(1.5), self.do("tasks"), pause=2)
        self.scene("lock-screen", self.do("lock"), pause=3, close=False)
        self.scene("lock-screen-keyboard", self.key("spc"), lambda: self.vm.click(1823, 1035), pause=1.5, close=False)
        self.vm.key("esc")
        self.vm.type(PASSWORD + "\n")
        wait(3)
        self.vm.run("/usr/lib/maxos/admin user-add kim 'Kim Lee' standard", check=True, stdin="coffee123\n")
        self.scene("switch-user", self.key("ctrl-alt-delete", 1.5), lambda: self.press("Switch user"), "Signed in", pause=2.5, close=False)

    def pages(self):
        self.furnish()
        self.profile("balanced")
        self.sign_in()
        wait(2)
        for page in ("display sound notifications power performance games drivers storage multitasking about network sharing bluetooth printers mouse keyboard shortcuts themes "
                     "wallpaper colors taskbar start fonts animations apps defaults startup windows accounts time language accessibility update restore security").split():
            self.scene(page, self.do("settings:" + page), pause=2.5, close=False)

    def light(self):
        self.furnish()
        self.profile("full")
        self.sign_in()
        wait(2)
        for theme in ("MaxOS Light", "Lagoon", "Dusk", "Classic bar", "High contrast"):
            name = theme.lower().replace(" ", "-")
            def pick(theme=theme):
                self.sees("Lagoon", 25)
                if theme == "High contrast":
                    self.scroll(8, 1100, 700)
                self.press(theme, 25)
                self.vm.move(1900, 480)
            self.scene(name, self.do("settings:themes"), pick, pause=3, close=False)
            self.vm.key("alt-f4")
            self.scene(name + "-files", self.do("openfile:/home/alex/Pictures/Lake"), "Day", lambda: self.user("maxos-shell do start"), pause=1.5)
            self.vm.key("alt-f4")
            wait(0.7)

    def lite(self):
        self.furnish()
        self.profile("lite")
        self.sign_in()
        wait(2)
        self.vm.move(1900, 480)  # nothing lights up there
        self.scene("desktop", close=False)
        self.scene("start-menu", self.do("start"))
        self.scene("files", self.do("openfile:/home/alex/Pictures/Lake"), "Day", self.do("quick"))
        self.vm.key("alt-f4")
        self.scene("settings", self.do("settings:performance"), pause=2.5, close="window")


if __name__ == "__main__":
    main(Pictures, __doc__, "pictures")
