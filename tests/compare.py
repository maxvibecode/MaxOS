#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compares MaxOS with another system in the same virtual machine.

    compare.py prepare SYSTEM ISO DISK        installs it and lets it settle
    compare.py memory  SYSTEM=DISK…           at rest, two minutes after signing in; all at the same time
    compare.py speed   SYSTEM=DISK… [--rounds 3]   start, programs and disk; one machine at a time
    compare.py table   [--markdown FILE]      the medians of everything measured so far

SYSTEM is maxos, maxos-lite, maxos-balanced, maxos-full or ubuntu. Results go to OUT/compare.json.

Every system gets the same virtual machine (4 GB, 4 processors, UEFI, 1920 x 1080, no 3D graphics
card, a network without internet) and is judged from the outside: something is finished when the
picture on the screen doesn't change any more. Nobody should use the computer while `speed` runs.
"""
import argparse
import concurrent.futures
import json
import os
import statistics
import subprocess
import sys
import time

import numpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from vm import VM, VMError, make_disk, overlay  # noqa: E402

WORK = "/var/tmp/maxos-build/compare"
PASSWORD = "secret12"
WAIT = 120  # seconds from signing in to looking at the memory
# What a person would open first. Both sides get the program that the system brings along
PROGRAMS = {
    "Files": ("org.maxos.Files", "org.gnome.Nautilus"),
    "Terminal": ("org.maxos.Terminal", "org.gnome.Ptyxis"),
    "Text editor": ("org.maxos.TextEditor", "org.gnome.TextEditor"),
    "Calculator": ("org.maxos.Calculator", "org.gnome.Calculator"),
    "Settings": ("org.maxos.Settings", "org.gnome.Settings"),
    "Firefox": ("firefox-esr", "firefox_firefox"),
}
DISK_TESTS = {
    "read one large file (MB/s)": "--rw=read --bs=1M --iodepth=8",
    "write one large file (MB/s)": "--rw=write --bs=1M --iodepth=8 --end_fsync=1",
    "read small pieces, many at once (IOPS)": "--rw=randread --bs=4k --iodepth=32",
    "write small pieces, many at once (IOPS)": "--rw=randwrite --bs=4k --iodepth=32 --end_fsync=1",
    "read small pieces, one by one (IOPS)": "--rw=randread --bs=4k --iodepth=1",
}


def say(text):
    print(time.strftime("%H:%M:%S ") + text, flush=True)


class Eyes:
    """Watches the screen from the outside"""

    def __init__(self, vm):
        self.vm = vm
        self.file = f"/dev/shm/eyes-{os.getpid()}-{vm.name}.ppm"

    def look(self):
        self.vm.cmd("screendump", filename=self.file)
        now = time.time()
        with open(self.file, "rb") as f:
            data = f.read()
        head = data.split(b"\n", 3)
        width, height = map(int, head[1].split())
        picture = numpy.frombuffer(head[3], dtype=numpy.uint8, count=width * height * 3).reshape(height, width, 3)
        return now, picture[::3, ::3].astype(numpy.int16)

    @staticmethod
    def different(one, other):
        """How much of the screen differs, from 0 to 1"""
        if one.shape != other.shape:
            return 1.0
        return float((numpy.abs(one - other) > 24).any(axis=2).mean())

    def finished(self, quiet=2.5, timeout=60, before=None, least=0.0):
        """Waits until nothing moves any more. Gives the moment from which on the screen looked like it does at
        the end, and the picture. With BEFORE, at least the part LEAST of the screen has to have changed."""
        frames, end = [self.look()], time.time() + timeout
        while time.time() < end:
            frames.append(self.look())
            now, last = frames[-1]
            still = next((t for t, p in reversed(frames) if self.different(p, last) > 0.004), None)
            if (still is None and now - frames[0][0] > quiet) or (still and now - still > quiet):
                if before is None or self.different(before, last) >= least:
                    break
            time.sleep(0.01)
        else:
            raise VMError("the screen did not come to rest")
        last = frames[-1][1]
        done = frames[-1][0]
        for t, p in reversed(frames):
            if self.different(p, last) > 0.004:
                break
            done = t
        return done, last

    def close(self):
        if os.path.exists(self.file):
            os.remove(self.file)


def base(system):
    return "maxos" if system.startswith("maxos") else system


def machine(system, disk, name, **more):
    return VM("compare-" + name, disk=disk, memory=4096, cpus=4, workdir=f"{WORK}/{name}", **more)


DRIVE = 0  # MB/s; without a limit the drive of the virtual machine is as fast as this computer's memory
OFFLINE = ["-nic", "user,model=virtio-net-pci,restrict=on"]


def kernel_began(vm):
    """The moment the kernel started, in this computer's time"""
    before = time.time()
    up = float(vm.run("cut -d' ' -f1 /proc/uptime")[1])
    return (before + time.time()) / 2 - up


def sign_in_screen(vm, eyes, system):
    """The moment from which the finished sign-in screen was there. A black screen or a picture of the start doesn't count."""
    program = "[m]axos-greeter" if base(system) == "maxos" else "[g]nome-shell"
    end = time.time() + 150
    while time.time() < end:
        done, picture = eyes.finished(quiet=3, timeout=120)
        if (picture > 40).mean() > 0.003 and vm.run(f"pgrep -f '{program}'")[0] == 0:
            return done
    raise VMError("the sign-in screen did not come")


def sign_in(vm, eyes, system):
    """Types the password. Gives the moment of the last key press, and when the desktop was finished."""
    if system == "ubuntu":  # the list of people comes first, and it doesn't listen at once
        for _ in range(6):
            _, before = eyes.look()
            vm.key("ret")
            try:
                eyes.finished(quiet=1.2, before=before, least=0.0015, timeout=6)
                break
            except VMError:
                pass
    vm.type(PASSWORD)
    time.sleep(0.4)
    _, before = eyes.look()
    pressed = time.time()
    vm.key("ret", hold=20)
    done, picture = eyes.finished(before=before, least=0.1, timeout=90)
    return pressed, done, picture


def programs_of(system):
    return {name: ids[0 if base(system) == "maxos" else 1] for name, ids in PROGRAMS.items()}


def launch(vm, eyes, desktop, warm=False):
    """Opens a program and gives the seconds until its window is finished"""
    if not warm:
        vm.run("sync; echo 3 > /proc/sys/vm/drop_caches; sleep 1")
    _, before = eyes.finished(quiet=1.0)
    began = time.time()
    vm.run(f"f=$(ls /usr/share/applications/{desktop}.desktop /var/lib/snapd/desktop/applications/{desktop}.desktop 2>/dev/null | head -n 1); "
           "line=$(sed -n 's/^Exec=//p' \"$f\" | head -n 1 | sed 's/ %[a-zA-Z]//g'); "
           "setsid systemd-run --user --scope -q --collect sh -c \"$line\" > /dev/null 2>&1 < /dev/null &", user="alex")
    done, _ = eyes.finished(before=before, least=0.02, timeout=60)
    return done - began


def close_window(vm, eyes):
    vm.key("alt-f4")
    eyes.finished(quiet=1.0)


# --- prepare --------------------------------------------------------------
ANSWERS = """#cloud-config
autoinstall:
  version: 1
  locale: en_US.UTF-8
  keyboard: {layout: us}
  source: {id: ubuntu-desktop-minimal}
  identity: {realname: Alex Kim, username: alex, hostname: ubuntu-pc, password: '%s'}
  storage: {layout: {name: direct}}
  packages: [qemu-guest-agent]
  shutdown: poweroff
"""


def install_ubuntu(iso, disk):
    folder = f"{WORK}/ubuntu-installer"
    os.makedirs(folder, exist_ok=True)
    for name in ("vmlinuz", "initrd"):
        if not os.path.exists(f"{folder}/{name}"):
            subprocess.run(["xorriso", "-osirrox", "on", "-indev", iso, "-extract", "/casper/" + name, f"{folder}/{name}"], check=True, capture_output=True)
    hashed = subprocess.run(["openssl", "passwd", "-6", PASSWORD], check=True, capture_output=True, text=True).stdout.strip()
    with open(f"{folder}/user-data", "w", encoding="utf-8") as f:
        f.write(ANSWERS % hashed)
    with open(f"{folder}/meta-data", "w", encoding="utf-8") as f:
        f.write("instance-id: compare\n")
    subprocess.run(["xorriso", "-as", "mkisofs", "-quiet", "-V", "CIDATA", "-o", f"{folder}/answers.iso", f"{folder}/user-data", f"{folder}/meta-data"], check=True, capture_output=True)
    make_disk(disk, "40G")
    vm = machine("ubuntu", disk, "install", iso=iso, extra_disks=[f"{folder}/answers.iso"],
                 extra=["-no-reboot", "-kernel", f"{folder}/vmlinuz", "-initrd", f"{folder}/initrd", "-append", "autoinstall quiet console=ttyS0"])
    vm.start()
    try:
        began = time.time()
        while time.time() - began < 3600:
            if vm.wait_off(20):
                say(f"Ubuntu installed in {time.time() - began:.0f} s")
                return
            vm.screenshot(f"{WORK}/ubuntu-install.png")
        raise VMError("the installation did not end")
    finally:
        vm.kill()


def install_maxos(iso, disk):
    import idle
    print(idle.install(argparse.Namespace(iso=iso, disk=disk, out=WORK, keep=True, jobs=1)))


def settle(system, disk):
    """The first start does a lot that later ones don't: first-time tasks, updates, the first window of each program"""
    vm = machine(system, disk, "settle")
    vm.start()
    eyes = Eyes(vm)
    try:
        vm.wait_agent(300)
        sign_in_screen(vm, eyes, system)
        vm.run("mkdir -p /home/alex/.config/maxos; touch /home/alex/.config/maxos/welcomed; chown -R alex: /home/alex/.config")
        sign_in(vm, eyes, system)
        vm.screenshot(f"{WORK}/{system}-first.png")
        if system == "ubuntu":  # its welcome: next, skip, next, next, finish
            for _ in range(8):
                if vm.run("pgrep -f '[g]nome-initial-setup --'")[0]:
                    break
                vm.click(1464, 194)
                time.sleep(2.5)
            vm.screenshot(f"{WORK}/{system}-welcomed.png")
        if vm.run("loginctl list-sessions --no-legend | grep -c alex")[1].strip() == "0":
            raise VMError(f"{system}: nobody is signed in, see {system}-first.png")
        say(f"{system}: signed in for the first time")
        for name, desktop in programs_of(system).items():
            if vm.run(f"ls /usr/share/applications/{desktop}.desktop /var/lib/snapd/desktop/applications/{desktop}.desktop 2> /dev/null | grep -c .")[1].strip() == "0":
                say(f"{system}: {name}: there is no {desktop}")
        vm.run("systemctl is-system-running --wait; which snap && snap wait system seed.loaded; for i in $(seq 90); do fuser -s /var/lib/dpkg/lock-frontend || break; sleep 4; done", timeout=600)
        code, out, err = vm.run("export DEBIAN_FRONTEND=noninteractive; apt-get update -qq && apt-get install -y -qq fio", timeout=600)
        say(f"{system}: fio is {'there' if code == 0 else 'MISSING: ' + (out + err)[-300:]}")
        for name, desktop in programs_of(system).items():
            try:
                launch(vm, eyes, desktop, warm=True)
                time.sleep(3)
                vm.screenshot(f"{WORK}/{system}-{name}.png")
                close_window(vm, eyes)
            except VMError as error:
                vm.screenshot(f"{WORK}/{system}-{name}.png")
                say(f"{system}: {name}: {error}")
        time.sleep(60)
        vm.run("sync; fstrim -a")
        vm.shutdown(120)
        say(f"{system}: ready")
    finally:
        eyes.close()
        vm.kill()


# --- measure --------------------------------------------------------------
def start(system, disk, name):
    copy = overlay(disk, f"{WORK}/{name}.qcow2")
    vm = machine(system, copy, name, nic=OFFLINE)
    vm.start()
    if DRIVE:
        vm.cmd("block_set_io_throttle", device="disk0", bps=DRIVE * 1_000_000, bps_rd=0, bps_wr=0, iops=80_000, iops_rd=0, iops_wr=0)
    eyes = Eyes(vm)
    # The menu waits a moment on both; the clock starts with the kernel
    vm.wait_agent(120)
    began = kernel_began(vm)
    done = sign_in_screen(vm, eyes, system)
    if base(system) == "maxos" and system != "maxos":
        profile = system.split("-")[1]
        vm.run(f"echo '{{\"profile\": \"{profile}\"}}' > /home/alex/.config/maxos/settings.json; chown alex: /home/alex/.config/maxos/settings.json")
    return vm, eyes, copy, began, done


def memory(system, disk):
    name = "memory-" + system
    vm, eyes, copy, _, _ = start(system, disk, name)
    try:
        _, done, _ = sign_in(vm, eyes, system)
        vm.push(f"{HERE}/idle_guest.py", "/run/idle_guest.py")
        time.sleep(max(0, WAIT - (time.time() - done)))
        vm.run("free -m > /run/idle.free; cat /proc/meminfo > /run/idle.meminfo; (setsid python3 /run/idle_guest.py /run/idle.free /run/idle.meminfo /run/idle.json 60 > /run/idle.log 2>&1 &)")
        time.sleep(80)
        code, out, _ = vm.run("cat /run/idle.json")
        if code:
            raise VMError(vm.run("cat /run/idle.log")[1])
        found = json.loads(out)
        found["free -m"] = vm.run("cat /run/idle.free")[1]
        vm.screenshot(f"{WORK}/{system}-rest.png")
        return found
    finally:
        eyes.close()
        vm.kill()
        os.remove(copy)


def speed(system, disk):
    """One round: start, sign in, programs, disk"""
    name = "speed-" + system
    found = {}
    vm, eyes, copy, began, shown = start(system, disk, name)
    try:
        found["kernel to sign-in screen (s)"] = shown - began
        pressed, done, _ = sign_in(vm, eyes, system)
        found["password to desktop (s)"] = done - pressed
        found["start, both together (s)"] = found["kernel to sign-in screen (s)"] + found["password to desktop (s)"]
        time.sleep(20)
        for program, desktop in programs_of(system).items():
            for warm in (False, True):
                found[f"{program}, {'opened again' if warm else 'first time'} (s)"] = launch(vm, eyes, desktop, warm)
                close_window(vm, eyes)
        vm.run("mkdir -p /home/alex/speed; chown alex: /home/alex/speed")
        for test, options in DISK_TESTS.items():
            code, out, err = vm.run(f"cd /home/alex/speed && fio --name=t --filename=t.bin --size=1G --direct=1 --ioengine=libaio --runtime=8 --time_based --refill_buffers --randrepeat=0 --output-format=json {options}", timeout=120)
            if code:
                raise VMError("fio: " + (out + err)[-400:])
            job = json.loads(out[out.index("{"):])["jobs"][0]
            side = job["read"] if "read" in options.split()[0] else job["write"]
            found[test] = side["iops"] if "IOPS" in test else side["bw_bytes"] / 1e6
        vm.run("rm -rf /home/alex/speed; sync")
        found["unpack, 1500 files (s)"], found["read them all (s)"], found["copy the folder (s)"] = real_files(vm)
        return found
    finally:
        eyes.close()
        vm.kill()
        os.remove(copy)


def real_files(vm):
    """What a person does: unpack an archive, read everything in it, copy the folder"""
    script = r"""
        cd /home/alex; rm -rf made copied made.tar
        python3 - <<'PY'
import os, random
random.seed(7)
words = [("%x" % random.getrandbits(40)).encode() for _ in range(4000)]
for i in range(1500):
    folder = f"made/{i % 30:02d}"
    os.makedirs(folder, exist_ok=True)
    size = random.choice((2_000, 8_000, 30_000, 120_000, 900_000))
    with open(f"{folder}/{i}.dat", "wb") as f:
        # Half of them text, half like pictures, which can't be made smaller
        f.write(b" ".join(random.choices(words, k=size // 11)) if i % 2 else random.randbytes(size))
PY
        tar -cf made.tar made; rm -rf made; sync; echo 3 > /proc/sys/vm/drop_caches; sleep 1
        t() { local a=$(date +%s%N); "$@"; echo $(( ($(date +%s%N) - a) / 1000000 )); }
        unpack() { tar -xf made.tar; sync; }
        all() { find made -type f -exec cat {} + > /dev/null; }
        copy() { cp -r made copied; sync; }
        t unpack; sync; echo 3 > /proc/sys/vm/drop_caches; sleep 1
        t all; echo 3 > /proc/sys/vm/drop_caches; sleep 1
        t copy; rm -rf made copied made.tar"""
    code, out, err = vm.run(script, timeout=180)
    if code:
        raise VMError("files: " + (out + err)[-400:])
    return [int(n) / 1000 for n in out.split()]


# --- the result -----------------------------------------------------------
def load(args):
    try:
        with open(f"{args.out}/compare.json", encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        return {}


def save(args, results):
    os.makedirs(args.out, exist_ok=True)
    with open(f"{args.out}/compare.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=1)


def table(results, speed="speed"):
    systems = [s for s in ("maxos-lite", "maxos-balanced", "maxos-full", "maxos", "ubuntu") if s in results]
    names = {"maxos-lite": "MaxOS, Lite", "maxos-balanced": "MaxOS, Balanced", "maxos-full": "MaxOS, Full glass", "maxos": "MaxOS", "ubuntu": "Ubuntu 26.04"}
    rows = ["| | " + " | ".join(names[s] for s in systems) + " |", "|---|" + "---|" * len(systems)]

    def row(name, values):
        rows.append(f"| {name} | " + " | ".join("–" if v is None else str(v) for v in values) + " |")

    rest = {s: results[s].get("memory") for s in systems}
    if any(rest.values()) and speed == "speed":
        row("memory in use, `free -m` (MB)", [r and r["memory"]["used"] for r in rest.values()])
        row("processes", [r and r["processes"] for r in rest.values()])
        row("processor busy at rest (%)", [r and r["cpu"]["busy percent"] for r in rest.values()])
        row("on the disk, without the swap file (MB)", [r and r["disk used"] for r in rest.values()])
    keys = list(dict.fromkeys(k for s in systems for r in results[s].get(speed, []) for k in r))
    for key in keys:
        values = []
        for s in systems:
            found = [r[key] for r in results[s].get(speed, []) if key in r]
            m = statistics.median(found) if found else None
            values.append(None if m is None else f"{m:,.0f}" if m >= 100 else f"{m:.2f}")
        row(key, values)
    return "\n".join(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default=os.path.join(os.path.dirname(HERE), "out", "compare"))
    p.add_argument("--rounds", type=int, default=3)
    p.add_argument("--markdown")
    p.add_argument("--drive", type=int, default=0, metavar="MB/s", help="speed: with a drive that isn't faster than that, like 550 for a usual SSD")
    p.add_argument("do", choices=("prepare", "settle", "memory", "speed", "table"))
    p.add_argument("what", nargs="*")
    args = p.parse_args()
    os.makedirs(WORK, exist_ok=True)
    globals()["DRIVE"] = args.drive
    part = f"speed, {args.drive} MB/s" if args.drive else "speed"
    results = load(args)
    if args.do == "prepare":
        system, iso, disk = args.what
        (install_ubuntu if system == "ubuntu" else install_maxos)(iso, disk)
        settle(system, disk)
    elif args.do == "settle":
        settle(*args.what)
    elif args.do == "memory":
        pairs = [w.split("=", 1) for w in args.what]
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            for (system, _), found in zip(pairs, pool.map(lambda pair: memory(*pair), pairs)):
                results.setdefault(system, {})["memory"] = found
                say(f"{system}: {found['memory']['used']} MB in use, {found['processes']} processes")
        save(args, results)
    elif args.do == "speed":
        for number in range(args.rounds):
            for system, disk in (w.split("=", 1) for w in args.what):
                found = speed(system, disk)
                results.setdefault(system, {}).setdefault(part, []).append(found)
                save(args, results)
                say(f"round {number + 1}, {system}: " + ", ".join(f"{k} {v:.2f}" for k, v in found.items()))
    text = table(results, part)
    if args.do in ("memory", "speed", "table"):
        print(text)
        if args.markdown:
            with open(args.markdown, "w", encoding="utf-8") as f:
                f.write(text + "\n")


if __name__ == "__main__":
    main()
