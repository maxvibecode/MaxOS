#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Installs real Windows programs on an installed MaxOS the way a person does, and starts them.

    windows.py DISK SETUPS [PROGRAM...] [--out DIR] [--jobs N] [--gpu std|virtio]

DISK is an installed system (user "alex", password "secret12"), used through copies. SETUPS is a folder
with the installers named in PROGRAMS; they are downloaded by the person who runs the test and are not
part of MaxOS. For every program: a double-click on the setup in Files, MaxOS's question, the setup's
own screens, the entry in the Start menu, starting from there, a picture of its window, and removing it.
"""
import argparse
import concurrent.futures
import json
import os
import re
import shutil
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from PIL import Image, ImageChops  # noqa: E402
from vm import VM, VMError, overlay  # noqa: E402

WORK = "/var/tmp/maxos-build/test"
PASSWORD = "secret12"

# file: the setup; menu: its name in the Start menu; window: title of the program; click: places to
# click on a page that doesn't go on with Enter (accepting a license, a button without focus);
# remove: the key for an uninstaller that has "No" chosen, or where to click when it lets go of the
# keyboard by itself, as MPC-HC's does; updates: it updates itself right after the
# setup and is ready when this part of it runs ("[s]team": so that the search doesn't find itself)
PROGRAMS = {
    "7-Zip": {"file": "7zip.7zip.msi", "menu": "7-Zip File Manager", "window": r"7-Zip|C:\\", "about": ".msi"},
    "Notepad++": {"file": "Notepad++.Notepad++.msi", "menu": "Notepad++", "window": r"Notepad\+\+", "about": ".msi"},
    "VLC": {"file": "VideoLAN.VLC.msi", "menu": "VLC media player", "window": r"VLC|Privacy", "about": ".msi", "click": [(749, 612), (1050, 696)]},
    "IrfanView": {"file": "IrfanSkiljan.IrfanView.exe", "menu": "IrfanView", "window": r"IrfanView", "about": ".exe", "remove": "alt-y"},
    "WinSCP": {"file": "WinSCP.WinSCP.msi", "menu": "WinSCP", "window": r"WinSCP|Login", "about": ".msi, 32-bit"},
    "PuTTY": {"file": "PuTTY.PuTTY.msi", "menu": "PuTTY", "window": r"PuTTY", "about": ".msi", "click": [(1050, 696)]},
    "Kodi": {"file": "XBMCFoundation.Kodi.exe", "menu": "Kodi", "window": r"Kodi", "about": ".exe, DirectX 11"},
    "Audacity": {"file": "Audacity.Audacity.msi", "menu": "Audacity", "window": r"Audacity", "about": ".msi", "click": [(747, 648), (1065, 696)]},
    "WinRAR": {"file": "RARLab.WinRAR.exe", "menu": "WinRAR", "window": r"WinRAR|evaluation copy", "about": ".exe"},
    "SumatraPDF": {"file": "SumatraPDF.SumatraPDF.exe", "menu": "SumatraPDF", "window": r"SumatraPDF", "about": ".exe", "click": [(1098, 705)], "moves": True},
    "Everything": {"file": "voidtools.Everything.msi", "menu": "Everything", "window": r"Everything", "about": ".msi"},
    "MPC-HC": {"file": "clsid2.mpc-hc.exe", "menu": "MPC-HC", "window": r"MPC-HC|Media Player Classic", "about": ".exe, DirectX video", "click": [(1074, 681)], "remove": (996, 555)},
    "foobar2000": {"file": "PeterPawlowski.foobar2000.exe", "menu": "foobar2000", "window": r"foobar2000", "about": ".exe"},
    "KeePass": {"file": "DominikReichl.KeePass.msi", "menu": "KeePass", "window": r"KeePass", "about": ".msi, .NET"},
    "Greenshot": {"file": "Greenshot.Greenshot.exe", "menu": "Greenshot", "window": r"Greenshot", "about": ".exe, 32-bit .NET", "tray": True, "click": [(759, 621), (1074, 681)]},
    "Steam": {"file": "Valve.Steam.exe", "menu": "Steam", "window": r"Steam", "about": ".exe, 32-bit", "updates": "[s]teamwebhelper"},
}


class Failed(Exception):
    pass


class Case:
    def __init__(self, name, args):
        self.name, self.args, self.options = name, args, PROGRAMS[name]
        self.slug = re.sub(r"\W+", "-", name.lower()).strip("-")
        self.steps, self.numbers = [], {}
        self.vm = None

    def shot(self, name):
        self.vm.screenshot(f"{self.args.out}/{self.slug}-{name}.png")

    def person(self, script, timeout=60):
        return self.vm.run(script, user="alex", timeout=timeout)[1].strip()

    def windows(self):
        """Titles of the open windows, the active one first"""
        answer = self.person("busctl --user --json=short call org.maxos.Shell / org.maxos.App Status")
        found = json.loads(json.loads(answer)["data"][0])["windows"]
        return [w["title"] for w in sorted(found, key=lambda w: not w["active"])]

    def until(self, what, test, timeout, pause=0.4):
        began = time.time()
        while time.time() - began < timeout:
            try:
                got = test()
                if got:
                    return got
            except (OSError, ValueError, KeyError, VMError):
                pass
            time.sleep(pause)
        self.shot("stuck")
        raise Failed(f"{what} did not happen within {timeout} s; windows: {self.windows()}")

    def done(self, step):
        self.steps.append(step)
        print(f"[{self.name}] ok   {step}", flush=True)

    def installed(self):
        return json.loads(self.person("maxos-wine apps --json 2>/dev/null") or "[]")

    def page(self):
        """A rough picture of the screen without the taskbar"""
        path = f"{self.args.out}/{self.slug}-page.png"
        self.vm.screenshot(path)
        with Image.open(path) as picture:
            return picture.convert("L").crop((0, 60, 1920, 1000)).resize((240, 118), Image.Resampling.BOX)

    def setup_screens(self):
        """Presses the chosen button of each page until the setup has ended"""
        began, last, still = time.time(), None, 0
        while time.time() - began < 150:
            time.sleep(1.3)
            running = self.person("pgrep -af 'maxos-wine (open|install)' | grep -v pgrep | head -1")
            now = self.windows()
            if not running and self.installed():
                return
            if now and "Mozilla Firefox" in now[0]:  # its maker says thank you on a web page, in front of the setup
                self.vm.key("alt-f4")
                continue
            if now and "Things" not in now[0]:  # never into Files, that would open the setup again
                page = self.page()
                same = last is not None and ImageChops.difference(page, last).getextrema()[1] < 40
                still, last = still + 1 if same else 0, page
                if (still > 1 or self.options.get("moves")) and self.options.get("click"):  # "moves": something on the page never stands still
                    for x, y in self.options["click"]:
                        self.vm.click(x, y)
                        time.sleep(0.5)
                    continue
                if still > 3:  # Enter does nothing here: go on to the next button
                    self.vm.key("tab")
                self.vm.key("ret")
        self.shot("stuck")
        raise Failed(f"the setup did not end; windows: {self.windows()}")

    def play(self):
        o = self.options
        disk = f"{WORK}/windows-{self.slug}.qcow2"
        overlay(self.args.disk, disk)
        self.vm = VM(f"win-{self.slug}", disk=disk, firmware="uefi", memory=self.args.memory, gpu=self.args.gpu, network=bool(o.get("updates")), workdir=f"{WORK}/windows-{self.slug}")
        try:
            self.vm.start()
            self.vm.wait_agent(90)
            self.until("The sign-in screen", lambda: self.vm.run("test -e /run/user/$(id -u _greetd)/maxos-ready && pgrep -f maxos-greeter")[1].strip(), 60)
            time.sleep(1)
            self.vm.run("mkdir -p /home/alex/Things /home/alex/.config/maxos && touch /home/alex/.config/maxos/welcomed && chown -R alex: /home/alex/Things /home/alex/.config")
            self.vm.push(os.path.join(self.args.setups, o["file"]), f"/home/alex/Things/{o['file']}")
            self.vm.run("chown -R alex: /home/alex/Things")
            self.vm.type(PASSWORD)
            time.sleep(0.4)
            self.vm.key("ret")
            self.until("The desktop", lambda: self.person("test -e /run/user/1000/maxos-ready && echo yes"), 40)
            time.sleep(2)
            self.person("maxos-shell do openfile:/home/alex/Things")
            self.until("The Files window", lambda: any("Things" in w for w in self.windows()), 20)
            time.sleep(1)
            self.vm.key("meta_l-up")  # the window fills the screen, so the first file is always at the same place
            time.sleep(1.2)
            self.shot("1-files")
            self.vm.double_click(255, 111)
            self.until("MaxOS's question", lambda: "Things" not in self.windows()[0], 30)
            time.sleep(0.8)
            self.shot("2-question")
            self.vm.key("ret")
            self.done("opens from Files")
            began = time.time()
            self.setup_screens()
            self.numbers["setup (s)"] = round(time.time() - began, 1)
            self.shot("3-installed")
            self.done("installs through its own screens")
            entries = self.until("The Start menu entry", lambda: self.person("ls ~/.local/share/applications/windows-*.desktop | grep -v windows-open"), 20)
            self.done("is in the Start menu: " + ", ".join(os.path.basename(e) for e in entries.split("\n")))
            if o.get("updates"):
                began = time.time()
                self.until("Its own update", lambda: self.person(f"pgrep -f '{o['updates']}'"), 400)
                self.numbers["its own update (s)"] = round(time.time() - began)
                self.vm.run("pkill -u alex -f '[.]exe'")
                time.sleep(3)
            for title in self.windows():  # some setups start the program or a web page at their end
                if "Things" not in title:
                    self.vm.key("alt-f4")
                    time.sleep(0.6)
            self.vm.key("meta_l")
            time.sleep(1)
            self.vm.type(o["menu"].lower())
            time.sleep(1)
            self.shot("4-start-menu")
            began = time.time()
            self.vm.key("ret")
            if o.get("tray"):
                self.until("The program", lambda: self.person(f"pgrep -fi '[{self.slug[0]}]{self.slug[1:]}'"), 60)
            else:
                self.until("The program's window", lambda: any(re.search(o["window"], w) and "Things" not in w for w in self.windows()), 60)
            self.numbers["start (s)"] = round(time.time() - began, 1)
            time.sleep(4)
            self.shot("5-running")
            self.done("starts from the Start menu")
            crashed = self.person("journalctl --user -b --no-pager | grep -ci 'Unhandled exception\\|has stopped working'")
            self.numbers["errors in the log"] = int(crashed or 0)
            name = self.installed()[0]["name"]
            self.vm.run("pkill -u alex -f '[.]exe'")
            time.sleep(1.5)
            self.person(f"(setsid maxos-wine uninstall --json {json.dumps(name)} > /tmp/uninstall.txt 2>&1 &); sleep 0.5")
            for _ in range(100):  # Everything waits for a minute by itself
                if not self.person("pgrep -f '[m]axos-wine uninstall'"):
                    break
                if "Things" not in self.windows()[0]:  # its own uninstaller asks something
                    self.vm.screenshot(f"{self.args.out}/{self.slug}-6-removing.png")
                    answer = o.get("remove", "ret")
                    self.vm.key(answer) if isinstance(answer, str) else self.vm.click(*answer)
                time.sleep(1)
            if name in [a["name"] for a in self.installed()]:
                self.shot("stuck")
                raise Failed(f"{name} is still installed after removing it: {self.person('tail -c 300 /tmp/uninstall.txt')}")
            self.done("can be removed")
            return True
        except (Failed, VMError, OSError) as error:
            print(f"[{self.name}] FAIL {error}", flush=True)
            self.steps.append(f"FAILED: {error}")
            return False
        except Exception:
            print(f"[{self.name}] FAIL {traceback.format_exc()}", flush=True)
            return False
        finally:
            self.vm.kill()
            os.remove(disk)
            shutil.rmtree(f"{WORK}/windows-{self.slug}", ignore_errors=True)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("disk")
    p.add_argument("setups")
    p.add_argument("programs", nargs="*", metavar="PROGRAM")
    p.add_argument("--out", default=os.path.join(os.path.dirname(HERE), "out", "test", "windows"))
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--gpu", default="virtio")
    p.add_argument("--memory", type=int, default=3072)
    args = p.parse_args()
    os.makedirs(args.out, exist_ok=True)
    os.makedirs(WORK, exist_ok=True)
    names = args.programs or [n for n in PROGRAMS if os.path.exists(os.path.join(args.setups, PROGRAMS[n]["file"]))]
    cases = [Case(n, args) for n in names]
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        good = list(pool.map(Case.play, cases))
    with open(f"{args.out}/report.json", "w", encoding="utf-8") as f:
        json.dump([{"program": c.name, "about": c.options["about"], "ok": g, "steps": c.steps, "numbers": c.numbers} for c, g in zip(cases, good)], f, indent=1)
    print(f"\n{sum(good)} of {len(good)} programs work")
    for c, g in zip(cases, good):
        print(f"  {'ok  ' if g else 'FAIL'} {c.name} ({c.options['about']}) {c.numbers}")
    sys.exit(0 if all(good) else 1)


if __name__ == "__main__":
    main()
