#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""pretend.py pad SECONDS | lid | touchpad: input devices that don't exist

pad: an Xbox controller that presses A and moves its left stick once a second.
lid: the lid of a laptop. "echo close > /run/lid" closes it, "echo open > /run/lid" opens it.
touchpad: "echo 3 up > /run/touchpad" swipes with three fingers. The others are down, left and right."""
import fcntl
import os
import struct
import sys
import time

EVENTS, KEYS, AXES, SWITCHES, CREATE, DESTROY = 0x40045564, 0x40045565, 0x40045567, 0x4004556D, 0x5501, 0x5502
SETUP, AXIS_SETUP, PROPERTY = 0x405C5503, 0x401C5504, 0x4004556E
what = sys.argv[1]
device = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)


def allow(kind, *codes):
    fcntl.ioctl(device, EVENTS, kind)
    for code in codes:
        fcntl.ioctl(device, {1: KEYS, 3: AXES, 5: SWITCHES}[kind], code)


def send(*events):
    for kind, code, value in (*events, (0, 0, 0)):
        os.write(device, struct.pack("<qqHHi", 0, 0, kind, code, value))


def create(bus, vendor, product, name):
    fcntl.ioctl(device, SETUP, struct.pack("<4H80sI", bus, vendor, product, 0x0114, name, 0))
    fcntl.ioctl(device, CREATE)
    time.sleep(1)


if what == "pad":
    allow(1, 0x130, 0x131, 0x133, 0x134, 0x136, 0x137, 0x13A, 0x13B, 0x13C, 0x13D, 0x13E)
    allow(3)
    for axis, low, high in ((0, -32768, 32767), (1, -32768, 32767), (2, 0, 255), (3, -32768, 32767), (4, -32768, 32767), (5, 0, 255), (16, -1, 1), (17, -1, 1)):
        fcntl.ioctl(device, AXES, axis)
        fcntl.ioctl(device, AXIS_SETUP, struct.pack("<H2x6i", axis, 0, low, high, 0, 0, 0))
    create(3, 0x045E, 0x028E, b"Microsoft X-Box 360 pad")
    for n in range(int(sys.argv[2])):
        send((1, 0x130, 1), (3, 0, 20000 if n % 2 else -20000))
        time.sleep(0.5)
        send((1, 0x130, 0))
        time.sleep(0.5)
elif what == "touchpad":
    TOOLS = {1: 0x145, 2: 0x14D, 3: 0x14E, 4: 0x14F}
    fcntl.ioctl(device, PROPERTY, 0)  # a pointer, not a screen
    fcntl.ioctl(device, PROPERTY, 2)  # and the whole of it is a button
    allow(1, 0x110, 0x14A, *TOOLS.values())
    allow(3)
    for axis, high, per_mm in ((0, 1300, 12), (1, 900, 12), (0x2F, 4, 0), (0x35, 1300, 12), (0x36, 900, 12), (0x39, 65535, 0)):
        fcntl.ioctl(device, AXES, axis)
        fcntl.ioctl(device, AXIS_SETUP, struct.pack("<H2x6i", axis, 0, 0, high, 0, 0, per_mm))
    create(0x18, 0x06CB, 0x7A13, b"Pretend Touchpad")
    os.mkfifo("/run/touchpad")
    touches = 1
    while True:
        with open("/run/touchpad") as orders:
            for order in orders:
                fingers, way = int(order.split()[0]), order.split()[1]
                x, y = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}[way]
                for step in range(26):
                    events = []
                    for finger in range(fingers):
                        events.append((3, 0x2F, finger))
                        if step == 0:
                            events.append((3, 0x39, touches + finger))
                        events += [(3, 0x35, 350 + finger * 200 + x * step * 14), (3, 0x36, 450 + y * step * 14)]
                    if step == 0:
                        events += [(1, 0x14A, 1), (1, TOOLS[fingers], 1)]
                    send(*events, (3, 0, 350 + x * step * 14), (3, 1, 450 + y * step * 14))
                    time.sleep(0.012)
                time.sleep(0.05)
                send(*(event for finger in range(fingers) for event in ((3, 0x2F, finger), (3, 0x39, -1))), (1, 0x14A, 0), (1, TOOLS[fingers], 0))
                touches += fingers
else:
    allow(5, 0)
    create(0x19, 0, 5, b"Lid Switch")
    os.mkfifo("/run/lid")
    while True:
        with open("/run/lid") as orders:
            for order in orders:
                send((5, 0, int(order.strip() == "close")))
fcntl.ioctl(device, DESTROY)
