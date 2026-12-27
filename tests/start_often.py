#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Starts the live system many times and shows what went wrong when the desktop did not come.

  python3 tests/start_often.py ISO [--times 12] [--jobs 3] [--firmware uefi] [--cpus 4]

One start in fifty that fails is one person in fifty who cannot install MaxOS.
"""
import argparse
import concurrent.futures
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vm import VM, VMError, make_disk  # noqa: E402

WORK = "/var/tmp/maxos-build/often"


def one(number, args):
    disk = f"{WORK}/{number}.qcow2"
    if args.disk:
        make_disk(disk, "25G")
    vm = VM(f"often-{number}", iso=args.iso, disk=disk if args.disk else None, firmware=args.firmware, memory=args.memory, cpus=args.cpus, workdir=f"{WORK}/{number}", extra=["-no-reboot"])
    try:
        vm.start()
        time.sleep(4 if args.firmware == "bios" else 6)
        vm.key("ret")
        began = time.time()
        vm.wait_agent(60)
        while time.time() - began < 45:
            try:
                if vm.run("test -e /run/user/1000/maxos-ready && echo yes", timeout=10)[1].strip() == "yes":
                    return number, round(time.time() - began, 1), ""
            except (OSError, VMError):
                pass
            time.sleep(0.4)
        vm.screenshot(f"{WORK}/{number}.png")
        log = vm.run("systemctl --failed --no-legend --plain; getent passwd live; id live; cat /run/greetd/config.toml; systemctl status maxos-live maxos-login --no-pager -l; "
                     "journalctl -b --no-pager -o short-monotonic | grep -iE 'maxos|live|passwd|useradd|usermod|greetd|firstboot|sysusers|fail|error' | head -150", timeout=30)[1]
        return number, None, log
    except (OSError, VMError) as problem:
        return number, None, f"{type(problem).__name__}: {problem}"
    finally:
        vm.kill()
        if args.disk:
            os.remove(disk)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("iso")
    p.add_argument("--times", type=int, default=12)
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--firmware", default="uefi")
    p.add_argument("--memory", type=int, default=4096)
    p.add_argument("--cpus", type=int, default=4)
    p.add_argument("--disk", action="store_true", help="with an empty drive in the computer")
    args = p.parse_args()
    os.makedirs(WORK, exist_ok=True)
    good, bad = [], []
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        for number, seconds, log in pool.map(lambda n: one(n, args), range(args.times)):
            if seconds is None:
                bad.append(number)
                with open(f"{WORK}/{number}.log", "w", encoding="utf-8") as f:
                    f.write(log)
                print(f"start {number}: FAILED, see {WORK}/{number}.log", flush=True)
            else:
                good.append(seconds)
    if good:
        print(f"{len(good)} of {args.times} reached the desktop, in {min(good)} to {max(good)} seconds after the menu")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
