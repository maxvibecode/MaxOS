#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Drivers, old processors and weak computers: what can be tested of them without the real devices.

    drivers.py DISK [SCENARIO...] [--out DIR] [--jobs N]

DISK is an installed MaxOS (tests/idle.py and tests/run.py --keep leave one). It isn't changed. "signed" loads a real
driver from the internet and works the blue screen of the firmware like a person. "weak" opens a browser with real
pages and measures from the outside how fast everything answers; nobody should use the computer meanwhile. "old" needs
MAXOS_TEST_ACCEL=tcg: only then a processor without newer instructions really refuses them. That is slow, about 10 minutes.
Needs /dev/kvm, tesseract, numpy and the packages of firmware.sh.
"""
import json
import os
import re
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from compare import Eyes  # noqa: E402
from person import Person, main  # noqa: E402
from vm import wait  # noqa: E402

# What people use every day, each with a way to see that it works
EVERYDAY = {
    "PowerShell": ("pwsh -NoLogo -NoProfile -Command '6 * 7'", "42"),
    "The terminal's commands": ("maxsh -c 'dir C:\\\\Users'", "alex"),
    "Python": ("python3 -c 'import ssl, sqlite3; print(6 * 7)'", "42"),
    "Firefox": ("cd /tmp && echo '<h1>Hello</h1>' > p.html && timeout 600 firefox-esr --headless --screenshot /tmp/p.png file:///tmp/p.html > /dev/null 2>&1; file /tmp/p.png", "PNG image"),
    "Windows programs": ("maxos-wine run 'C:\\windows\\system32\\cmd.exe' /c 'echo 64 works' 2> /dev/null", "64 works"),
    "32-bit Windows programs": ("maxos-wine run 'C:\\windows\\syswow64\\cmd.exe' /c 'echo 32 works' 2> /dev/null", "32 works"),
    "Videos": ("mpv --no-config --really-quiet av://lavfi:testsrc2=size=320x180:rate=10:duration=1 --o=/tmp/v.mkv --ovc=mpeg4 && mpv --no-config --really-quiet --vo=null --ao=null /tmp/v.mkv && echo played", "played"),
    "Speech": ("""python3 -c 'import ctypes; e = ctypes.CDLL("libespeak-ng.so.1"); print(e.espeak_Initialize(2, 0, None, 0), e.espeak_Synth(b"Hello", 6, 0, 0, 0, 1, None, None))'""", "22050 0"),
    "Encryption": ("gpgconf --version | head -1; openssl speed -seconds 1 -evp aes-128-gcm 2>&1 | tail -1", "AES-128-GCM"),
}
# Long, with pictures, with a map: about what somebody has open
PAGES = ("https://en.wikipedia.org/wiki/Operating_system", "https://www.debian.org/", "https://www.openstreetmap.org/#map=13/52.5160/13.3780", "https://en.wikipedia.org/wiki/Lake")


class Drivers(Person):
    """Somebody with an unusual computer"""
    SCENARIOS = {
        "signed": {"about": "A driver with Secure Boot on: built, signed, and the firmware learns its key", "firmware": "secureboot"},
        "weak": {"about": "2 GB of memory, two processors, no graphics card, and a browser open", "gpu": "std"},
        "old": {"about": "One of the first 64-bit processors, without any newer instruction"},
    }

    def machine(self):
        if self.name == "old":
            return {"extra": ["-cpu", "Opteron_G1"], "memory": 3072}
        if self.name == "weak":
            return {"memory": 2048, "cpus": 2}
        return {}

    def loads(self, module):
        """What the kernel says to a driver: fine, not signed, or no such device"""
        return self.sh(f"modprobe {module} 2>&1; modprobe -r {module} 2> /dev/null; true")

    def signed(self):
        self.check("Secure Boot is on", "SecureBoot enabled" in self.sh("mokutil --sb-state"))
        found = json.loads(self.sh("/usr/lib/maxos/drivers-admin install broadcom 2> /dev/null | tail -n 1", timeout=900))
        self.check("The driver is built and signed", found.get("done") and re.fullmatch(r"[1-9]{8}", found.get("code") or ""), found)
        self.check("Without the person's yes, the kernel refuses it", "rejected" in self.loads("wl"), self.loads("wl"))
        self.user("maxos-shell do settings:drivers")
        self.sees("One step is left", 20)
        self.picture("what is left to do")
        code = found["code"]
        digits = re.sub(r"\D", "", self.last)  # one or two may be misread
        alike = max(sum(a == b for a, b in zip(digits[i:i + 8], code)) for i in range(max(1, len(digits) - 7)))
        self.check("Settings shows the code", alike >= 5, (code, digits))

        self.vm.run("(sleep 0.3; systemctl reboot) > /dev/null 2>&1 &", timeout=10)
        self.until("The blue screen", lambda: self.find("MOK management"), 90, 0.5)
        self.picture("blue screen")
        self.vm.key("ret")
        self.sees("Enroll MOK", 15)
        self.picture("the menu")
        self.vm.key("down")
        self.vm.key("ret")
        # The firmware's letters are too small to be read reliably. Whether it worked is seen after the start.
        for name, keys in (("view or continue", ("down", "ret")), ("yes or no", ("down", "ret")), ("the code", (*code, "ret")), ("the key is known", ("ret",))):
            wait(2.5)
            self.picture(name)
            for key in keys:
                self.vm.key(key)
                wait(0.15)
        self.up()
        wait(1.5)
        self.sign_in()
        self.check("The firmware knows the key now", "already enrolled" in self.sh("mokutil --test-key /var/lib/dkms/mok.pub; true"))
        self.check("And the kernel takes the driver, with Secure Boot still on", self.loads("wl") == "" and "SecureBoot enabled" in self.sh("mokutil --sb-state"), self.loads("wl"))
        self.user("maxos-shell do settings:drivers")
        self.sees("Secure Boot is on", 20)
        self.check("Settings has nothing left to ask", not self.find("One step is left"), self.last)
        self.picture("nothing left to do")

        self.sh("/usr/lib/maxos/drivers-admin remove broadcom", timeout=300)
        self.check("The driver can be removed again", "not found" in self.loads("wl") and self.sh("dkms status") == "", (self.loads("wl"), self.sh("dkms status")))

    def answers(self, eyes, what, act, back=None, times=5, limit=0.6):
        """How long it takes until something happens on the screen, and until it is finished, in milliseconds"""
        firsts, lasts = [], []
        for _ in range(times):
            _, before = eyes.finished(quiet=0.5, timeout=20)
            began, first, last = time.time(), None, None
            act()
            while time.time() - began < 15:
                now, picture = eyes.look()
                if eyes.different(before, picture) > 0.0005:
                    first, last = first or now, now
                before = picture
                if first and now - last > 0.5:
                    break
            if not first:
                self.check(what, False, "nothing happened on the screen")
                return
            firsts.append((first - began) * 1000)
            lasts.append((last - began) * 1000)
            if back:
                back()
                wait(0.4)
        first, last = statistics.median(firsts), statistics.median(lasts)
        self.numbers[what] = f"answers after {first:.0f} ms (at worst {max(firsts):.0f}), finished after {last:.0f} ms (at worst {max(lasts):.0f})"
        self.check(what, first < 200 and last < limit * 1000, self.numbers[what])

    def weak(self):
        def key(keys):
            return lambda: self.vm.key(keys, hold=20)
        self.check("It picks Lite by itself", "lite" in self.sh("cat /run/maxos/profile"), self.sh("cat /run/maxos/profile"))
        self.numbers["memory before the browser (MB)"] = self.sh("free -m | awk 'NR == 2 {print $3 \" of \" $2}'")
        self.user("printf 'Dear Kim,\\n%.0s' $(seq 60) > ~/letter.txt; systemd-run --user --quiet --collect firefox-esr " + " ".join(f"'{p}'" for p in PAGES))
        self.until("Firefox", lambda: self.front().startswith("firefox"), 60)
        wait(25)
        self.picture("a browser with four pages")
        self.numbers["memory with the browser (MB)"] = self.sh("free -m | awk 'NR == 2 {print $3 \" of \" $2 \", still free for programs: \" $7} NR == 3 {print \", moved out: \" $3}' | tr -d '\\n'")
        eyes = Eyes(self.vm)
        try:
            self.answers(eyes, "The page scrolls", key("pgdn"))
            self.answers(eyes, "The browser changes to the next page", key("ctrl-tab"), limit=1.5)
            self.answers(eyes, "The Start menu opens", key("meta_l"), key("esc"))
            self.answers(eyes, "Quick settings open", key("meta_l-a"), key("esc"))
            self.answers(eyes, "Files opens", key("meta_l-e"), key("alt-f4"), limit=2.5)
            self.user("maxos-shell do openfile:/home/alex/letter.txt")
            self.until("The editor", lambda: "TextEditor" in self.front(), 20)
            wait(1)
            self.answers(eyes, "The editor selects a text", key("ctrl-a"), key("right"))
            self.answers(eyes, "Alt + Tab changes the window", key("alt-tab"), limit=0.8)
            self.picture("in the middle of the work")
        finally:
            eyes.close()
        self.numbers["memory at the end (MB)"] = self.sh("free -m | awk 'NR == 2 {print $3 \" of \" $2 \", still free for programs: \" $7} NR == 3 {print \", moved out: \" $3}' | tr -d '\\n'")
        self.numbers["time lost waiting for memory"] = self.sh("head -n 1 /proc/pressure/memory")
        killed = self.sh("journalctl -k -b --no-pager -o cat | grep -i 'out of memory\\|oom-kill\\|oom_reaper' | head -3")
        self.check("No program was closed for lack of memory", not killed and self.opened("firefox"), killed)

    def old(self):
        flags = self.sh("grep -m1 ^flags /proc/cpuinfo").split()
        self.check("The processor has nothing newer than SSE3", not {"ssse3", "sse4_1", "sse4_2", "popcnt", "avx", "cx16"} & set(flags), " ".join(flags))
        self.picture("desktop on an old processor")
        for name, (command, answer) in EVERYDAY.items():
            said = self.sh(command, user="alex", timeout=900)
            self.check(f"{name}: works", answer in said, said[-300:])
        for app in ("Files", "Settings", "Store", "TextEditor", "Terminal"):
            self.app(f"org.maxos.{app}", 60)
        self.picture("programs on an old processor")
        self.check("MaxOS's own programs open", True)
        broken = self.sh("journalctl -b -k --no-pager -o cat | grep -i 'invalid opcode' | sort | uniq -c; coredumpctl list --no-legend 2> /dev/null | tail -5")
        self.check("No program asked for an instruction that isn't there", not broken, broken)


if __name__ == "__main__":
    main(Drivers, __doc__, "test-drivers")
