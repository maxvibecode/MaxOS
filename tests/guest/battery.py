#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""battery.py PERCENT [unplugged] [charging]: what the pretend laptop's battery says, see ../laptop.asl"""
import subprocess
import sys


def put(at, value):
    with open("/dev/port", "r+b", 0) as port:
        port.seek(0x70)
        port.write(bytes([at]))
        port.seek(0x71)
        port.write(bytes([value]))


put(0x60, 100 - int(sys.argv[1]))
put(0x61, "unplugged" in sys.argv)
put(0x62, "charging" in sys.argv)
subprocess.run(["udevadm", "trigger", "--action=change", "--subsystem-match=power_supply"], check=True)
