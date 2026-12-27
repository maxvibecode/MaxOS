#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Measures an installed MaxOS at rest: memory, processor, processes, services and disk.

    idle.py ISO [--profiles lite,full] [--out DIR] [--wait 120] [--disk FILE]

Installs the ISO through its own screens, then signs in once per profile, each time on a fresh
copy of the disk, and looks two minutes after signing in. The processor is watched for a minute.
Virtual machine: 4 GB, 4 processors, UEFI, no 3D graphics card. Needs /dev/kvm.
"""
import argparse
import concurrent.futures
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run as test  # noqa: E402
from vm import overlay  # noqa: E402


ALONE = 45  # seconds without a word before the measured minute: every command from outside goes into the system's log


def install(args):
    test.SCENARIOS["idle"] = {"about": "for measuring", "firmware": "uefi"}
    s = test.Scenario("idle", args)
    s.disk = args.disk
    os.makedirs(s.out, exist_ok=True)
    try:
        s.install()
    finally:
        if s.vm:
            s.vm.kill()
    return s.numbers


def measure(profile, args):
    name = "idle-" + profile
    test.SCENARIOS[name] = {"about": "at rest, " + profile, "firmware": "uefi"}
    s = test.Scenario(name, args)
    os.makedirs(s.out, exist_ok=True)
    s.disk = overlay(args.disk, f"{test.WORK}/{name}-{os.getpid()}.qcow2")
    try:
        s.start()
        s.vm.wait_agent(120)
        s.sign_in_screen()
        time.sleep(1)
        # Not the first time this person signs in, and with this profile
        s.sh(f"mkdir -p /home/alex/.config/maxos; echo '{{\"profile\": \"{profile}\"}}' > /home/alex/.config/maxos/settings.json; touch /home/alex/.config/maxos/welcomed; chown -R alex: /home/alex/.config")
        began = time.time()
        s.sign_in()
        desktop = time.time() - began
        s.vm.push(f"{HERE}/idle_guest.py", "/run/idle_guest.py", 0o644)
        time.sleep(max(0, args.wait - ALONE - (time.time() - began)))
        s.sh(f"(setsid sh -c 'sleep {ALONE}; free -m > /run/idle.free; cat /proc/meminfo > /run/idle.meminfo; exec python3 /run/idle_guest.py /run/idle.free /run/idle.meminfo /run/idle.json 60' > /run/idle.log 2>&1 &)")
        time.sleep(ALONE + 75)
        s.until("The numbers", lambda: s.sh("test -s /run/idle.json && echo yes"), 60)
        found = json.loads(s.sh("cat /run/idle.json"))
        s.shot("desktop")
        found["desktop after the password (s)"] = round(desktop, 1)
        found["profile"] = profile
        found["window manager"] = s.sh("pgrep -u alex -l maxwm")
        return found
    finally:
        s.vm.kill()
        os.remove(s.disk)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("iso")
    p.add_argument("--profiles", default="lite,full")
    p.add_argument("--out", default=os.path.join(os.path.dirname(HERE), "out", "idle"))
    p.add_argument("--wait", type=float, default=120)
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--disk", help="an installed system to use again; made when missing")
    args = p.parse_args()
    args.disk = args.disk or f"{test.WORK}/idle.qcow2"
    os.makedirs(args.out, exist_ok=True)
    os.makedirs(test.WORK, exist_ok=True)
    with open("/proc/cpuinfo", encoding="ascii", errors="replace") as f:
        machine = next((line.split(":", 1)[1].strip() for line in f if line.startswith("model name")), "")
    report = {"machine": machine, "iso": os.path.basename(args.iso), "iso MB": round(os.path.getsize(args.iso) / 1048576)}
    if not os.path.exists(args.disk):
        report["installation"] = install(args)
    profiles = args.profiles.split(",")
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        report["profiles"] = dict(zip(profiles, pool.map(lambda n: measure(n, args), profiles)))
    with open(args.out + "/idle.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    for name, r in report["profiles"].items():
        print(f"\n{name}: {r['memory']['used']} MB in use, {r['processes']} processes ({r['threads']} threads), processor {r['cpu']['busy percent']} % busy, {r['cpu']['switches per second']} switches/s, "
              f"{r['disk']['written KB per minute']} KB written/min, {len(r['services'])}+{len(r['user services'])} services, {len(r['timers'])}+{len(r['user timers'])} timers, {r['packages']} packages, {r['installed size']} MB of them, {r['disk used']} MB on disk (and {r['swap file']} MB swap file)\n  {r['start']}")


if __name__ == "__main__":
    main()
