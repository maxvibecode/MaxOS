#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""What single settings of MaxOS bring, each measured with and without it in the same virtual machine.

    settings.py DISK [SCENARIO...] [--out DIR] [--jobs 1]

DISK is an installed MaxOS. It isn't changed. "memory" compares the settings for compressed memory in a computer with
2 GB that has to make room, "compression" compares Btrfs with and without compression, both also with a slow drive. "games"
plays something while other programs want every processor. The results belong into docs/TUNING.md. They only count when
nobody uses the computer meanwhile. Takes about 6 minutes.
"""
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from person import Person, main  # noqa: E402
from vm import wait  # noqa: E402

DRIVES = {"drive as fast as memory": (0, 0), "SSD (550 MB/s)": (550_000_000, 80_000), "slow drive (120 MB/s)": (120_000_000, 1500)}

# One program lies idle with much memory while another reads files again and again. Then the person comes back to the first.
MEMORY = r'''
import json, mmap, os, random, subprocess, sys, time
idle, files = int(sys.argv[1]) << 20, int(sys.argv[2]) << 20
random.seed(3)
if len(sys.argv) > 3:  # the idle program
    memory = mmap.mmap(-1, idle)
    page = [random.randbytes(1300) + bytes(2796) for _ in range(64)]  # about as compressible as the memory of real programs
    for at in range(0, idle, 4096):
        memory[at:at + 4096] = page[random.randrange(64)][:-8] + at.to_bytes(8, "little")
    print("ready", flush=True)
    sys.stdin.readline()
    parts = list(range(0, idle, 65536))
    random.shuffle(parts)
    began, worst = time.perf_counter(), 0
    for part in parts:
        one = time.perf_counter()
        for at in range(part, part + 65536, 4096):
            memory[at]
        worst = max(worst, time.perf_counter() - one)
    print(time.perf_counter() - began, worst, flush=True)
    sys.exit()
paths, total = [], 0
for folder, _, names in sorted(os.walk("/usr/lib/x86_64-linux-gnu")):
    for name in sorted(names):
        path = os.path.join(folder, name)
        if not os.path.islink(path) and total < files:
            paths.append(path)
            total += os.path.getsize(path)
def swapped():
    return next(int(line.split()[1]) for line in open("/proc/vmstat") if line.startswith("pswpout")) * 4096 / 1e6
before, rounds = swapped(), []
other = subprocess.Popen([sys.executable, __file__, sys.argv[1], sys.argv[2], "idle"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
other.stdout.readline()
for _ in range(5):
    began = time.perf_counter()
    for path in paths:
        with open(path, "rb", buffering=0) as f:
            while f.read(1 << 20):
                pass
    rounds.append(time.perf_counter() - began)
other.stdin.write("\n")
other.stdin.flush()
back, worst = map(float, other.stdout.readline().split())
other.wait()
moved = swapped() - before
print(json.dumps({"reading the files (s)": sum(rounds[1:]) / 4, "back in the first program (s)": back, "longest pause there (ms)": worst * 1000, "moved out (MB)": moved}))
'''

DISK = r'''
set -e
cd /home/alex; rm -rf t; mkdir t; btrfs property set t compression "$1"
used() { sync; btrfs filesystem sync /; df --output=used -B 1000000 / | tail -1; }
now() { date +%s%N; }
before=$(used)
echo 3 > /proc/sys/vm/drop_caches
a=$(now); tar -xf /dev/shm/files.tar -C t; sync; b=$(now)
after=$(used)
echo 3 > /proc/sys/vm/drop_caches; sleep 0.5
c=$(now); find t -type f -exec cat {} + > /dev/null; d=$(now)
echo $(((b - a) / 1000000)) $(((d - c) / 1000000)) $((after - before))
rm -rf t
'''


class Settings(Person):
    SCENARIOS = {
        "memory": {"about": "Swapping early into compressed memory, one page at a time"},
        "compression": {"about": "Btrfs with light compression"},
        "games": {"about": "The larger processor share of a game"},
    }

    def machine(self):
        return {"memory": 2048 if self.name == "memory" else 4096, "cpus": 2 if self.name == "games" else 4}

    def drive(self, limit):
        self.vm.cmd("block_set_io_throttle", device="disk0", bps=limit[0], bps_rd=0, bps_wr=0, iops=limit[1], iops_rd=0, iops_wr=0)

    def compare(self, what, found):
        """Rows for the table: the middle of all rounds, and how far they are apart"""
        for name, rounds in found.items():
            self.numbers[f"{what}, {name}"] = ", ".join(
                f"{key} {statistics.median(r[key] for r in rounds):.2f} ({min(r[key] for r in rounds):.2f} to {max(r[key] for r in rounds):.2f})" for key in rounds[0])

    def memory(self):
        self.put(MEMORY, "/run/pressure.py")
        kinds = {"swappiness 60, cluster 3 (stock, MaxOS)": (60, 3), "swappiness 150, cluster 3": (150, 3),
                 "swappiness 60, cluster 0": (60, 0), "swappiness 150, cluster 0": (150, 0)}
        for drive, limit in DRIVES.items():
            self.drive(limit)
            found = {name: [] for name in kinds}
            for turn in range(3 if limit[0] != 120_000_000 else 2):
                for name, (swappiness, cluster) in list(kinds.items())[::1 if turn % 2 else -1]:
                    self.sh(f"sysctl -qw vm.swappiness={swappiness} vm.page-cluster={cluster}; systemctl restart maxos-zram; sync; echo 3 > /proc/sys/vm/drop_caches; sleep 1")
                    found[name].append(json.loads(self.sh("python3 /run/pressure.py 1700 450", timeout=240)))
            self.compare(drive, found)
        self.check("All kinds were measured", True)

    def compression(self):
        self.put(DISK, "/run/disk.sh")
        self.sh("cd /usr && find lib/python3 lib/firefox-esr lib/x86_64-linux-gnu/qt6 share -not -path 'share/wine*' -type f -print0 | tar --null -T - -cf /dev/shm/files.tar 2>/dev/null; ls -l /dev/shm/files.tar", timeout=120)
        self.numbers["files"] = self.sh("tar -tf /dev/shm/files.tar | wc -l; stat -c '%s bytes' /dev/shm/files.tar").replace("\n", " files, ")
        for drive, limit in DRIVES.items():
            self.drive(limit)
            found = {"without compression": [], "zstd:1 (MaxOS)": []}
            for turn in range(3 if limit[0] != 120_000_000 else 2):
                for name, kind in list(zip(found, ("no", "zstd")))[::1 if turn % 2 else -1]:
                    write, read, size = map(int, self.sh(f"bash /run/disk.sh {kind}", timeout=240).split())
                    found[name].append({"unpack (s)": write / 1000, "read (s)": read / 1000, "on the disk (MB)": size})
            self.compare(drive, found)
        self.check("Both kinds were measured", True)

    def games(self):
        # A program that must draw 60 pictures a second, known as a game by its entry in the Start menu
        self.user("""mkdir -p ~/.local/share/applications; printf '%s\\n' '[Desktop Entry]' Type=Application Name=Runner 'Categories=Game;' StartupWMClass=runner 'Exec=sh /home/alex/runner.sh' > ~/.local/share/applications/runner.desktop
cat > ~/runner.sh <<'E'
exec mpv --no-config --fs --vo=wlshm --wayland-app-id=runner --no-audio --framedrop=vo --msg-level=all=error,statusline=status \\
	--term-status-msg='${frame-drop-count} ${estimated-frame-number}' 'av://lavfi:testsrc2=size=1920x1080:rate=60:duration=14' > /home/alex/runner.log 2>&1
E""")
        found = {"share as every program": [], "larger share (MaxOS)": [], "nothing else running": []}
        for turn in range(3):
            for name, wanted, load in (("share as every program", False, True), ("larger share (MaxOS)", True, True), ("nothing else running", True, False)):
                self.prefer("games", "priority", wanted)
                wait(0.5)
                if load:
                    self.user("systemd-run --user -q --unit=app-work --slice=app.slice sh -c 'for i in 1 2 3 4 5 6 7 8; do (while :; do :; done) & done; wait'")
                self.user("rm -f ~/runner.log; systemd-run --user -q --collect maxos-shell do open:runner")
                self.until("The game", lambda: self.front() == "runner", 30)
                wait(2)
                unit = self.user("systemctl --user list-units --plain --no-legend 'app-*runner*' | awk '{print $1; exit}'").strip()
                weight = self.user(f"systemctl --user show '{unit}' -p CPUWeight --value").strip()
                if turn == 0:
                    self.check(f"{name}: the weight is {'1000' if wanted else 'the usual one'}", (weight == "1000") == wanted, (unit, weight))
                    self.picture(name)
                self.until("The end of the game", lambda: self.front() != "runner", 40)
                last = self.user("tr '\\r' '\\n' < ~/runner.log | grep -aoE '[0-9]+ [0-9]+' | tail -1").split()
                self.user("systemctl --user stop app-work 2> /dev/null || true")
                found[name].append({"pictures left out": int(last[0]), "of": int(last[1])})
                wait(1)
        self.compare("60 pictures a second", found)

    def prefer(self, part, name, value):
        """Changes a setting like the switch in Settings does"""
        self.user(f"""python3 - <<'E'
import json, os
path = os.path.expanduser("~/.config/maxos/settings.json")
settings = json.load(open(path)) if os.path.exists(path) else {{}}
settings.setdefault("{part}", {{}})["{name}"] = {value}
with open(path + ".new", "w") as f:
    json.dump(settings, f)
os.replace(path + ".new", path)
E""")

    def put(self, text, path):
        self.vm.run(f"cat > {path}", stdin=text)


if __name__ == "__main__":
    main(Settings, __doc__, "test-settings")
