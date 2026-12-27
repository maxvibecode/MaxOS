#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Windows games: Direct3D 9 (32-bit), 11 and 12 over the whole screen. First the way MaxOS picks for this machine
without a graphics card, then the ways for cards with Vulkan 1.3 and with Vulkan 1.1.

    games.py DISK [--profile lite|balanced|full] [--jobs N] [--out DIR]

Needs the compilers g++-mingw-w64-x86-64 and g++-mingw-w64-i686. Without a graphics card the processor draws, so the
pictures a second only compare the ways with each other."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image  # noqa: E402

from person import WORK, Person, main  # noqa: E402
from vm import wait  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PROGRAMS = (("9", "i686", 9), ("11", "x86_64", 11), ("12", "x86_64", 12))
WAYS = {"as MaxOS picks here": None, "DXVK and VKD3D-Proton": {"11": "dxvk", "12": "vkd3d-proton"}, "older DXVK": {"11": "dxvk1", "12": "none"}}


class Games(Person):
    SCENARIOS = {"direct3d": {"about": "Programs for Windows with Direct3D 9, 11 and 12"}}

    def machine(self):
        return {**super().machine(), "memory": 4096, "cpus": 4}

    def programs(self):
        for kind in ("x86_64", "i686"):
            made = f"{WORK}/{self.name}/draw3d-{kind}.exe"
            subprocess.run([f"{kind}-w64-mingw32-g++", "-O2", "-static", "-mwindows", "-o", made, f"{HERE}/guest/draw3d.cpp",
                            "-ld3d9", "-ld3d11", "-ld3d12", "-ldxgi", "-ld3dcompiler_47", "-ldxguid"], check=True)
            self.user(f"mkdir -p ~/Games/{kind}")
            self.vm.push(made, f"/home/alex/Games/{kind}/draw3d.exe")
        self.sh("chown -R alex: /home/alex/Games")

    def direct3d(self):
        self.programs()
        for name, kind, version in PROGRAMS:
            self.user(f"""mkdir -p ~/.local/share/applications; printf '%s\\n' '[Desktop Entry]' Type=Application 'Name=Direct3D {name}' 'Categories=Game;' \\
'Path=/home/alex/Games/{kind}' 'Exec=maxos-wine run /home/alex/Games/{kind}/draw3d.exe {version} 7' > ~/.local/share/applications/direct3d-{name}.desktop""")
        self.say("The computer: " + self.sh("cat /run/maxos/hardware | tr '\\n' ' '"))
        self.user("maxos-wine set ~/Games/i686/draw3d.exe graphics=vulkan", 120)  # without a card for it, the program has to start all the same
        for way, mode in WAYS.items():
            if mode:
                self.pretend(mode)
            for name, kind, _ in PROGRAMS:
                if name != "12" or not mode or mode["12"] != "none":
                    self.play(way, name, kind)

    def pretend(self, mode):
        """As if the graphics card could do this. Mesa's drawing by the processor can."""
        self.user(f"""python3 - <<'E'
import sys
sys.path.insert(0, "/usr/lib/maxos")
import maxos_windows as windows
windows.direct3d_mode()
path = windows.CACHE + "/direct3d.json"
windows.save(path, {{**windows.load(path, None), "mode": {mode!r}}})
E""")

    def play(self, way, name, kind):
        self.user(f"rm -f ~/Games/{kind}/draw3d.txt; systemd-run --user -q --collect maxos-shell do open:direct3d-{name}")
        what = f"Direct3D {name}, {way}"
        self.until(what, lambda: any(w["active"] and w["title"].startswith("Direct3D") for w in self.shell()["windows"]), 60, 0.3)
        wait(3)
        unit = self.user("systemctl --user list-units --plain --no-legend 'app-*direct3d*' | awk '{print $1; exit}'").strip()
        weight = self.user(f"systemctl --user show '{unit}' -p CPUWeight --value").strip()
        self.picture(what)
        self.vm.screenshot(f"{WORK}/{self.name}/now.png")
        picture = Image.open(f"{WORK}/{self.name}/now.png").convert("RGB")
        w, h = picture.size
        middle, corner = picture.getpixel((w // 2, h * 6 // 10)), picture.getpixel((20, 20))
        near = lambda a, b: all(abs(x - y) < 14 for x, y in zip(a, b))  # noqa: E731
        self.until(f"The end of {what}", lambda: self.user(f"cat ~/Games/{kind}/draw3d.txt").strip() not in ("", "started"), 60, 0.5)
        result = self.user(f"cat ~/Games/{kind}/draw3d.txt").strip()
        self.check(f"{what}: draws the right picture", near(middle, (255, 128, 0)) and near(corner, (26, 51, 204)) and "pictures" in result, (middle, corner, result))
        if WAYS[way]:
            self.check(f"{what}: Vulkan draws", "GTX 470" not in result, result)  # that is what Wine's own Direct3D calls every card
        self.check(f"{what}: gets the share of a game", weight == "1000", (unit, weight))
        self.say(f"{what}: {result}")
        self.until("The desktop again", lambda: not any(w["title"].startswith("Direct3D") for w in self.shell()["windows"]), 20, 0.3)


if __name__ == "__main__":
    main(Games, __doc__, "test-games")
