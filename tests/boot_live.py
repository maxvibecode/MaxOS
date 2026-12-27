# SPDX-License-Identifier: GPL-3.0-or-later
"""Boots the live ISO with one firmware and reports how far it gets.

    boot_live.py ISO FIRMWARE [OUTPUT_DIR] [--usb] [--lite] [--memory MB]
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vm import VM  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("iso")
p.add_argument("firmware", choices=["bios", "uefi", "secureboot"])
p.add_argument("out", nargs="?", default="/var/tmp/maxos-build/live")
p.add_argument("--usb", action="store_true", help="attach the ISO as a USB drive")
p.add_argument("--memory", type=int, default=4096)
p.add_argument("--display", default="1920x1080")
p.add_argument("--settle", type=float, default=6)
a = p.parse_args()

vm = VM(f"live-{a.firmware}", iso=a.iso, firmware=a.firmware, memory=a.memory,
        iso_as="usb" if a.usb else "cdrom",
        display=tuple(int(n) for n in a.display.split("x")))
ok = False
try:
    vm.start()
    time.sleep(3)
    vm.screenshot(f"{a.out}/{a.firmware}-menu.png")
    vm.key("ret")
    seconds = vm.wait_agent(120)
    print(f"[{a.firmware}] system up after {seconds:.1f} s")
    time.sleep(a.settle)
    vm.screenshot(f"{a.out}/{a.firmware}-desktop.png")
    for label, cmd in [
        ("firmware", "[ -d /sys/firmware/efi ] && echo UEFI || echo BIOS"),
        ("secure boot", "mokutil --sb-state 2>&1 | head -1"),
        ("kernel", "uname -r; cat /sys/kernel/security/lockdown"),
        ("boot", "systemd-analyze 2>&1 | head -2"),
        ("failed units", "systemctl --failed --no-legend --plain"),
        ("session", "ps -eo user:12,rss:8,args --sort=-rss | grep -Ei 'maxwm|labwc|maxshell|foot|greetd' | grep -v grep | cut -c1-130"),
        ("memory", "free -m"),
        ("errors", "journalctl -b -p err --no-pager -q | cut -c1-180 | tail -15"),
    ]:
        rc, out, err = vm.run(cmd)
        print(f"[{a.firmware}] {label}: {(out + err).strip()}")
    ok = True
except Exception as e:  # noqa: BLE001 - report and keep the evidence
    print(f"[{a.firmware}] FAILED: {e}")
    try:
        vm.screenshot(f"{a.out}/{a.firmware}-failed.png")
    except Exception as e2:  # noqa: BLE001
        print("no screenshot:", e2)
    print(vm.serial()[-3000:])
finally:
    vm.kill()
sys.exit(0 if ok else 1)
