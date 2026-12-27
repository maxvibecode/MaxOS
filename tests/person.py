# SPDX-License-Identifier: GPL-3.0-or-later
"""Uses an installed MaxOS like a person does: reads the screen, clicks on words and types.

The tests devices.py and apps.py are built on this. Every scenario gets a copy of the disk, so the original
isn't changed. Needs /dev/kvm, tesseract and numpy.
"""
import argparse
import concurrent.futures
import difflib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback

import numpy
from PIL import Image, ImageChops, ImageFilter, ImageOps, ImageStat

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from run import Failed, Scenario  # noqa: E402
from vm import VM, VMError, overlay, wait  # noqa: E402

WORK = "/var/tmp/maxos-build/person"


def same(one, other):
    """Whether two words are the same. In a long one the picture reader may be wrong about a letter."""
    return one == other or (min(len(one), len(other)) >= 9 and difflib.SequenceMatcher(None, one, other).ratio() >= 0.9)


def colored(picture):
    """The buttons in a strong color: left, top, right, bottom"""
    small = numpy.asarray(picture)[::4, ::4].astype(int)
    strong = (small.max(2) - small.min(2) > 80) & (small.max(2) > 150)
    left, found = {(int(y), int(x)) for y, x in zip(*numpy.nonzero(strong))}, []
    while left:
        spots, part = [left.pop()], []
        while spots:
            y, x = spots.pop()
            part.append((y, x))
            for near in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if near in left:
                    left.remove(near)
                    spots.append(near)
        ys, xs = [p[0] for p in part], [p[1] for p in part]
        box = min(xs), min(ys), max(xs) + 1, max(ys) + 1
        wide, high = box[2] - box[0], box[3] - box[1]
        if wide >= 12 and 6 <= high <= 14 and len(part) > 0.55 * wide * high:
            found.append(tuple(4 * n for n in box))
    return found


class Person(Scenario):
    """Somebody in front of one computer. The scenarios are methods of the classes made from this one."""
    SCENARIOS = {}

    def __init__(self, name, args):  # noqa: super().__init__ is for installations
        self.name, self.args, self.out = name, args, os.path.join(args.out, name)
        self.options = self.SCENARIOS[name]
        self.checks, self.numbers, self.vm, self.last = [], {}, None, ""
        self.disk = f"{WORK}/{name}.qcow2"
        self.pictures = 0
        self.read = {}  # what is written on a button, by its pixels

    # --- eyes and hands ---
    def words(self, simple=False):
        """The lines of text on the screen, each with its words and where they are"""
        path = f"{WORK}/{self.name}/look.png"
        if not simple:
            self.vm.screenshot(path)
        whole = Image.open(path).convert("RGB")
        picture = whole.convert("L")
        size = (picture.width * 2, picture.height * 2)
        if not simple:  # what differs from the most frequent brightness around it, so text on buttons counts as well
            around = picture.resize((picture.width // 4, picture.height // 4), Image.Resampling.NEAREST).filter(ImageFilter.ModeFilter(7))
            picture = ImageOps.invert(ImageChops.difference(picture.resize(size, Image.Resampling.LANCZOS), around.resize(size, Image.Resampling.NEAREST)).point(lambda v: min(255, int(v * 1.6))))
        else:
            picture = (ImageOps.invert(picture) if ImageStat.Stat(picture).mean[0] < 120 else picture).resize(size, Image.Resampling.LANCZOS)
        data = io.BytesIO()
        picture.save(data, "PNG")
        table = subprocess.run(["tesseract", "-", "-", "--psm", "11", "tsv"], input=data.getvalue(), capture_output=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"}, check=True).stdout.decode()
        lines = {}
        for row in table.splitlines()[1:]:
            part = row.split("\t")
            if len(part) == 12 and part[11].strip():
                lines.setdefault(tuple(part[1:5]), []).append((part[11].strip(), *(int(n) // 2 for n in part[6:10])))
        if not simple:  # dark words on a colored button get lost in a whole picture
            for box in colored(whole):
                lines[box] = self.button(whole.crop(box), *box[:2])
        lines = {place: line for place, line in lines.items() if line}
        self.last = " | ".join(" ".join(w[0] for w in line) for line in lines.values())
        return list(lines.values())

    def button(self, picture, left, top):
        """The words on one button"""
        pixels = picture.tobytes()
        if pixels not in self.read:
            large = ImageOps.expand(ImageOps.autocontrast(picture.convert("L").resize((picture.width * 3, picture.height * 3), Image.Resampling.LANCZOS)), 24, picture.convert("L").getpixel((picture.width // 2, 3)))
            data = io.BytesIO()
            large.save(data, "PNG")
            table = subprocess.run(["tesseract", "-", "-", "--psm", "7", "tsv"], input=data.getvalue(), capture_output=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"}, check=True).stdout.decode()
            rows = [row.split("\t") for row in table.splitlines()[1:]]
            self.read[pixels] = [(row[11].strip(), *(int(n) for n in row[6:10])) for row in rows if len(row) == 12 and re.search(r"\w", row[11])]
        return [(word, left + (x - 24) // 3, top + (y - 24) // 3, wide // 3, high // 3) for word, x, y, wide, high in self.read[pixels]]

    def find(self, text, nth=0):
        """The middle of a text on the screen, or None. From top to bottom, so nth=-1 is the lowest."""
        wanted, seen_before = [re.sub(r"\W", "", w).lower() for w in text.split()], ""
        for simple in (False, True):
            found = []
            for line in self.words(simple):
                seen = [re.sub(r"\W", "", w[0]).lower() for w in line]
                for i in range(len(seen) - len(wanted) + 1):
                    if all(same(*pair) for pair in zip(seen[i:i + len(wanted)], wanted)):
                        part = line[i:i + len(wanted)]
                        left, right = part[0][1], part[-1][1] + part[-1][3]
                        spot = (left + right) // 2, part[0][2] + part[0][4] // 2
                        if not any(abs(spot[0] - x) < 14 and abs(spot[1] - y) < 14 for x, y in found):
                            found.append(spot)
            found.sort(key=lambda spot: (spot[1] // 12, spot[0]))
            self.last = seen_before = f"{seen_before} {self.last}".strip()
            if -len(found) <= nth < len(found):
                return found[nth]
        return None

    def sees(self, text, timeout=15):
        self.until(f"The text “{text}”", lambda: self.find(text), timeout, 0.4)

    def press(self, text, timeout=15, nth=0, times=1, button="left"):
        """Clicks on a text"""
        spot = []

        def there():
            place = self.find(text, nth)
            spot[:] = [place] if place else []
            return place
        self.until(f"The text “{text}”", there, timeout, 0.4)
        wait(0.5)  # a question waits a moment before it takes an answer
        self.vm.click(*spot[0], button=button, count=times)
        wait(0.4)

    def finger(self, *spots, seconds=0.08):
        """Touches the display (needs virtio-multitouch-pci). With several spots the finger goes from one to the next."""
        width, height = self.vm.display

        def at(x, y):
            return [{"type": "mtt", "data": {"type": "data", "slot": 0, "tracking-id": 7, "axis": axis, "value": int(value * 32767 / (size - 1))}}
                    for axis, value, size in (("x", x, width), ("y", y, height))]

        def tell(kind, number, *more, button=None):
            events = [{"type": "mtt", "data": {"type": kind, "slot": 0, "tracking-id": number, "axis": "x", "value": 0}}, *more]
            if button is not None:
                events.append({"type": "btn", "data": {"button": "touch", "down": button}})
            self.vm.cmd("input-send-event", events=events)
        tell("begin", 7, *at(*spots[0]), button=True)
        wait(seconds)
        for (x1, y1), (x2, y2) in zip(spots, spots[1:]):
            for step in range(1, 13):
                tell("update", 7, *at(x1 + (x2 - x1) * step / 12, y1 + (y2 - y1) * step / 12))
                wait(0.016)
        tell("end", -1, button=False)
        wait(0.12)

    def pad(self, text, hit=None):
        """Types on the keyboard of the lock and sign-in screens with the mouse, or with a finger; see LockKeys.qml"""
        width, height = self.vm.display
        wide = min(width - 48, 1000)
        unit = (wide - 84) / 15
        tall = max(38, min(52, unit * 0.86))
        for letter in text:
            for row, (keys, before) in enumerate((("`1234567890-=", -6), ("qwertyuiop[]", unit * 0.45), ("asdfghjkl;'\\", unit * 0.8), ("zxcvbnm,./", unit * 1.5 + 3))):
                if letter in keys:
                    place = (width - wide) / 2 + before + 6 + keys.index(letter) * (unit + 6) + unit / 2, height - 80 - 5 * tall - 24 + row * (tall + 6) + tall / 2
                    hit(place) if hit else self.vm.click(*place)

    def scroll(self, clicks, x=900, y=500):
        """Turns the wheel and waits until the page stands still"""
        self.vm.scroll(x, y, clicks)
        wait(1)

    def picture(self, name):
        self.pictures += 1
        self.shot(f"{self.pictures:02} {name}")

    def user(self, script, timeout=30):
        return self.sh(script, user="alex", timeout=timeout)

    def shell(self, user="alex"):
        """What the desktop says about itself"""
        self.last = self.sh("busctl --user --json=short call org.maxos.Shell / org.maxos.App Status 2>/dev/null", user=user)
        return json.loads(json.loads(self.last)["data"][0]) if self.last else {}

    def front(self):
        """The program that has the keyboard"""
        return next((w["app"] for w in self.shell().get("windows", []) if w["active"]), "")

    def opened(self, *names):
        """Whether a window is there whose title or program has one of these words"""
        return any(name.lower() in str(w).lower() for w in self.shell().get("windows", []) for name in names)

    def own(self, path, file="settings"):
        """What this person changed: own("taskbar.pinned"), own("colors.accent", "theme")"""
        value = json.loads(self.sh(f"cat /home/alex/.config/maxos/{file}.json 2>/dev/null || echo '{{}}'"))
        for part in path.split("."):
            value = value.get(part) if isinstance(value, dict) else None
        return value

    def app(self, name, timeout=20):
        """Opens an app of MaxOS and waits until it has the keyboard"""
        self.user(f"maxos-shell do open:{name}")
        self.until(name, lambda: self.front() == name, timeout, 0.3)
        wait(0.7)

    def give(self, *names):
        """Puts files of guest/ into the computer"""
        for name in names:
            path = name if name.startswith("/") else os.path.join(HERE, "guest", name)
            place = f"{WORK}/{self.name}/{os.path.basename(name)}"
            with open(path, "rb") as f:
                data = f.read()
            with open(place, "wb") as f:
                f.write(data.replace(b"\r\n", b"\n") if name.endswith((".sh", ".py", ".html")) else data)
            self.vm.push(place, f"/root/{os.path.basename(name)}", 0o755)

    def background(self, script):
        self.sh(f"systemd-run --quiet --collect {script}")

    def browser(self, page):
        self.sh(f"install -o alex -g alex -m644 /root/{page} /home/alex/{page}")
        self.user(f"systemd-run --user --quiet --collect firefox-esr /home/alex/{page}")

    # --- one scenario ---
    def machine(self):
        """What is special about the computer, for VM()"""
        return {}

    def start(self, **more):
        settings = {"memory": 2560, "cpus": 3, "display": (1280, 800), "firmware": self.options.get("firmware", "uefi"), "gpu": self.options.get("gpu", "virtio")}
        self.vm = VM(f"person-{self.name}", disk=self.disk, workdir=f"{WORK}/{self.name}/vm", **{**settings, **self.machine(), **more})
        self.vm.start()

    def up(self):
        self.vm.wait_agent(90)
        self.sign_in_screen()

    def run(self):
        shutil.rmtree(self.out, ignore_errors=True)
        os.makedirs(self.out)
        os.makedirs(f"{WORK}/{self.name}/vm", exist_ok=True)
        began, error = time.time(), ""
        try:
            overlay(self.args.disk, self.disk)
            self.start()
            self.up()
            self.sh("mkdir -p /home/alex/.config/maxos; touch /home/alex/.config/maxos/welcomed")
            if self.args.profile:
                self.sh(f"""python3 - <<'E'
import json, os
path = "/home/alex/.config/maxos/settings.json"
settings = json.load(open(path)) if os.path.exists(path) else {{}}
settings["profile"] = "{self.args.profile}"
json.dump(settings, open(path, "w"))
E""")
            self.sh("chown -R alex: /home/alex/.config")
            wait(1.5)
            self.sign_in()
            wait(1)
            getattr(self, self.name)()
        except Exception as problem:  # noqa: BLE001 - every problem becomes part of the report
            error = str(problem) or type(problem).__name__
            self.check("The test reached its end", False, error)
            if not isinstance(problem, (Failed, VMError)):
                traceback.print_exc()
            self.save_log()
        finally:
            if self.vm:
                try:
                    self.shot("last")
                except Exception:  # noqa: BLE001
                    pass
                self.vm.kill()
        good = all(c["ok"] for c in self.checks)
        if good:
            os.remove(self.disk)
            shutil.rmtree(f"{WORK}/{self.name}", ignore_errors=True)
        self.say(f"{'PASSED' if good else 'FAILED'} in {time.time() - began:.0f} s")
        return {"scenario": self.name, "about": self.options["about"], "ok": good, "seconds": round(time.time() - began), "checks": self.checks, "numbers": self.numbers, "error": error}


def main(kind, about, folder):
    """The command line of such a test"""
    p = argparse.ArgumentParser(description=about, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("disk")
    p.add_argument("names", nargs="*", metavar="SCENARIO", help=", ".join(kind.SCENARIOS))
    p.add_argument("--out", default=os.path.join(HERE, "..", "out", folder))
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--profile", choices=("lite", "balanced", "full"), help="instead of the one that MaxOS picks for such a computer")
    args = p.parse_args()
    if unknown := set(args.names) - set(kind.SCENARIOS):
        p.error(f"unknown: {', '.join(unknown)}")
    began = time.time()
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        results = list(pool.map(lambda n: kind(n, args).run(), args.names or kind.SCENARIOS))
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "report.json"), "w", encoding="utf-8") as f:
        json.dump({"seconds": round(time.time() - began), "results": results}, f, indent=2)
    print()
    for r in results:
        print(f"{'PASSED' if r['ok'] else 'FAILED'}  {r['scenario']:<10} {r['about']}")
        for c in r["checks"]:
            if not c["ok"]:
                print(f"        FAIL {c['what']}: {c['detail']}")
        for key, value in r["numbers"].items():
            print(f"        {key}: {value}")
    sys.exit(0 if all(r["ok"] for r in results) else 1)
