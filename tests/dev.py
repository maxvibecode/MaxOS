#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""A virtual machine that keeps running between commands. For development.

  dev.py [-n NAME] start [--iso FILE] [--disk FILE] [--firmware bios|uefi|secureboot] [--memory MB] [--gpu virtio|gl|std]
                         [--display WxH] [--usb-iso] [--new-disk SIZE] [--extra-disk FILE] [--usb FILE]
                         [--base FILE: a disk that is copied, not changed]
  dev.py [-n NAME] do STEP...      steps, in order:
      shot=NAME  key=ctrl-alt-t  type=TEXT  click=X,Y  right=X,Y  double=X,Y  move=X,Y  drag=X1,Y1,X2,Y2
      scroll=X,Y,CLICKS  wait=SECONDS  agent  run=COMMAND (root)  user=COMMAND (the person at the desktop)
      film=NAME,SECONDS,PICTURES       a sheet with pictures of the next seconds
  dev.py [-n NAME] push FILE TARGET [MODE] | pull FILE TARGET | stop
"""
import argparse
import json
import os
import socket
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vm import VM, make_disk, overlay  # noqa: E402

BASE = "/var/tmp/maxos-build/vm"
SHOTS = os.environ.get("SHOTS", "/root/shots")


def attach(name):
    with open(f"{BASE}/{name}.json", encoding="utf-8") as f:
        state = json.load(f)
    vm = VM.__new__(VM)
    vm.name, vm.sock_dir, vm.display, vm.dir, vm._buf = name, state["sock_dir"], tuple(state["display"]), state["dir"], b""
    vm.started = state["started"]

    class Running:
        pid = state["pid"]

        def poll(self):
            return None if os.path.exists(f"/proc/{self.pid}") else 0
    vm.proc = Running()
    vm.qmp = socket.socket(socket.AF_UNIX)
    vm.qmp.settimeout(60)
    vm.qmp.connect(vm.sock_dir + "/qmp")
    vm._read_qmp()
    vm.cmd("qmp_capabilities")
    return vm


def person(vm):
    out = vm.run("loginctl list-sessions --no-legend | awk '$4==\"seat0\" || $5==\"seat0\" {print $3}' | grep -v _greetd | head -1")[1].strip()
    return out or vm.run("getent passwd 1000 | cut -d: -f1")[1].strip()


def film(vm, name, seconds, count):
    from PIL import Image, ImageDraw
    start, frames = time.time(), []
    for i in range(int(count)):
        time.sleep(max(0, start + i * float(seconds) / int(count) - time.time()))
        at = time.time() - vm.started
        vm.screenshot(f"{vm.dir}/frame{i}.png")
        frames.append((at, i))
    columns, w, h = 6, 320, 180
    sheet = Image.new("RGB", (columns * w, -(-len(frames) // columns) * h))
    draw = ImageDraw.Draw(sheet)
    for n, (at, i) in enumerate(frames):
        x, y = n % columns * w, n // columns * h
        try:
            picture = Image.open(f"{vm.dir}/frame{i}.png").convert("RGB")
            picture.thumbnail((w, h))
            sheet.paste(picture, (x, y))
        except OSError:
            pass
        draw.rectangle((x, y, x + 44, y + 12), fill="black")
        draw.text((x + 2, y), f"{at:.1f} s", fill="yellow")
    sheet.save(f"{SHOTS}/{name}.png")


def do(vm, steps):
    code = 0
    for step in steps:
        what, _, value = step.partition("=")
        numbers = [int(float(n)) for n in value.split(",")] if what in ("click", "right", "double", "move", "drag", "scroll") else []
        if what == "shot":
            vm.screenshot(f"{SHOTS}/{value}.png")
        elif what == "film":
            film(vm, *value.split(","))
        elif what == "key":
            vm.key(value)
        elif what == "type":
            vm.type(value.replace("\\n", "\n"))
        elif what == "click":
            vm.click(*numbers)
        elif what == "right":
            vm.click(*numbers, button="right")
        elif what == "double":
            vm.double_click(*numbers)
        elif what == "move":
            vm.move(*numbers)
        elif what == "drag":
            vm.drag(*numbers)
        elif what == "scroll":
            vm.scroll(*numbers)
        elif what == "reset":
            vm.cmd("system_reset")
        elif what == "wait":
            time.sleep(float(value))
        elif what == "agent":
            print(f"up after {vm.wait_agent():.1f} s")
        elif what in ("run", "user"):
            code, out, err = vm.run(value, user=person(vm) if what == "user" else None, timeout=float(os.environ.get("LIMIT", "120")))
            print((out + err).rstrip())
        else:
            sys.exit(f"unknown step: {step}")
    return code


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-n", "--name", default="dev")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("start")
    s.add_argument("--iso")
    s.add_argument("--disk")
    s.add_argument("--new-disk", metavar="SIZE")
    s.add_argument("--extra-disk", action="append", default=[])
    s.add_argument("--usb")
    s.add_argument("--base")
    s.add_argument("--firmware", default="uefi")
    s.add_argument("--nvram", help="what the firmware remembers: uefi-vars.fd of another virtual machine")
    s.add_argument("--memory", type=int, default=4096)
    s.add_argument("--cpus", type=int, default=4)
    s.add_argument("--gpu", default="virtio")
    s.add_argument("--display", default="1920x1080")
    s.add_argument("--usb-iso", action="store_true")
    s.add_argument("--offline", action="store_true")
    s.add_argument("--extra", default="")
    sub.add_parser("do").add_argument("steps", nargs="+")
    q = sub.add_parser("push")
    q.add_argument("file"), q.add_argument("target"), q.add_argument("mode", nargs="?", default="644")
    q = sub.add_parser("pull")
    q.add_argument("file"), q.add_argument("target")
    sub.add_parser("stop")
    a = p.parse_args()

    if a.command == "start":
        disk = a.disk
        if a.new_disk:
            os.makedirs(BASE, exist_ok=True)
            disk = make_disk(a.disk or f"{BASE}/{a.name}.qcow2", a.new_disk)
        if a.base:
            disk = overlay(a.base, f"{BASE}/{a.name}.qcow2")
        vm = VM(a.name, usb=a.usb, disk=disk, iso=a.iso, firmware=a.firmware, memory=a.memory, cpus=a.cpus, gpu=a.gpu, extra_disks=a.extra_disk, network=not a.offline,
                display=tuple(int(n) for n in a.display.split("x")), iso_as="usb" if a.usb_iso else "cdrom", extra=a.extra.split(), nvram=a.nvram)
        vm.start()
        with open(f"{BASE}/{a.name}.json", "w", encoding="utf-8") as f:
            json.dump({"pid": vm.proc.pid, "sock_dir": vm.sock_dir, "display": vm.display, "dir": vm.dir, "started": vm.started}, f)
        return print("started")
    vm = attach(a.name)
    if a.command == "do":
        sys.exit(do(vm, a.steps))
    if a.command == "push":
        vm.push(a.file, a.target, int(a.mode, 8))
    elif a.command == "pull":
        vm.pull(a.file, a.target)
    elif a.command == "stop":
        vm.cmd("quit")
    return None


if __name__ == "__main__":
    main()
