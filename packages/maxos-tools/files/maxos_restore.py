# SPDX-License-Identifier: GPL-3.0-or-later
"""Restore points: earlier states of the system to go back to.

  maxos-restore list [--json]        show the restore points
  maxos-restore create [TITLE]       make one now
  maxos-restore to ID                go back to one at the next start
  maxos-restore delete ID            remove one

A restore point is a snapshot of the system's Btrfs subvolume "@", kept in
"@points", and hard links to the kernels it needs in /boot/points. Personal files
live in "@home" and are never touched. The boot menu lists the points too, and an
initramfs script (scripts/local-premount/maxos-restore) can put one back before
anything else starts.
"""
import argparse
import datetime
import json
import os
import shutil
import sys

from maxos_system import boot_menu, fail, is_live, now, read, root_device, run, show, top, write

BOOT = "/boot/points"
KEEP = 6  # automatic points


def points():
    found = []
    for name in os.listdir(BOOT) if os.path.isdir(BOOT) else []:
        try:
            info = json.loads(read(f"{BOOT}/{name}/info.json"))
            found.append({"id": name, "time": info["time"], "kind": info["kind"], "title": info["title"]})
        except (ValueError, KeyError):
            continue
    return sorted(found, key=lambda p: -p["time"])


def create(title, kind="manual", menu=True):
    name = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
    with top() as t:
        os.makedirs(f"{t}/@points", exist_ok=True)
        run("btrfs", "subvolume", "snapshot", "-r", f"{t}/@", f"{t}/@points/{name}")
    folder = f"{BOOT}/{name}"
    os.makedirs(folder)
    # The kernels stay for as long as a point needs them, without using space twice
    kernels = sorted(f for f in os.listdir("/boot") if f.startswith(("vmlinuz-", "initrd.img-")))
    for file in kernels:
        os.link(f"/boot/{file}", f"{folder}/{file}")
    newest = run("linux-version", "list").split()
    newest = run("linux-version", "sort", "--reverse", *newest).split()[0] if newest else os.uname().release
    write(f"{folder}/info.json", json.dumps({"time": now(), "kind": kind, "title": title, "kernel": newest}))
    prune()
    if menu:
        boot_menu()
    return name


def in_use():
    """The point that a prepared update or one on trial would go back to"""
    for file in ("/boot/next/info.json", "/boot/trial.json"):
        try:
            return json.loads(read(file))["point"]
        except (ValueError, KeyError):
            continue
    return ""


def delete(name):
    if not name.replace("-", "").isalnum():
        fail("There is no such restore point.")
    if name == in_use():
        fail("An update that is ready needs this restore point. It can go after the next restart.")
    with top() as t:
        if os.path.isdir(f"{t}/@points/{name}"):
            run("btrfs", "subvolume", "delete", f"{t}/@points/{name}")
    if os.path.isdir(f"{BOOT}/{name}"):
        shutil.rmtree(f"{BOOT}/{name}")


def prune():
    """Keeps the newest automatic points, and fewer of them on a full disk."""
    disk, boot = shutil.disk_usage("/"), shutil.disk_usage("/boot")
    keep = 2 if disk.free < disk.total * 0.1 or boot.free < 120 << 20 else KEEP
    needed = in_use()
    for point in [p for p in points() if p["kind"] != "manual" and p["id"] != needed][keep:]:
        delete(point["id"])


def go_back(name):
    """The next start goes through the same entry of the boot menu that a person would
    choose there. The system is exchanged before anything runs from it."""
    if not any(p["id"] == name for p in points()):
        fail("There is no such restore point.")
    with top() as t:
        if not os.path.isdir(f"{t}/@points/{name}"):
            fail("The files of this restore point are gone.")
    if f"--id point-{name} " not in read("/boot/grub/grub.cfg"):
        boot_menu()
    run("grub-reboot", f"earlier>point-{name}")


def describe(old):
    """Makes the system that was replaced a restore point like the others."""
    folder = f"{BOOT}/{old}"
    os.makedirs(folder, exist_ok=True)
    kernels = [f for f in os.listdir("/boot") if f.startswith(("vmlinuz-", "initrd.img-"))]
    for file in kernels:
        if not os.path.exists(f"{folder}/{file}"):
            os.link(f"/boot/{file}", f"{folder}/{file}")
    versions = [f.split("-", 1)[1] for f in kernels if f.startswith("vmlinuz-")]
    newest = run("linux-version", "sort", "--reverse", *versions).split()[0]
    write(f"{folder}/info.json", json.dumps({"time": now(), "kind": "restore", "title": "Before going back", "kernel": newest}))


def boot_files(folder):
    """Makes /boot hold exactly the kernels in a folder. The new menu comes before the old
    kernels go, so that it never points to a file that isn't there."""
    wanted = {f for f in os.listdir(folder) if os.path.isfile(f"{folder}/{f}") and not f.endswith(".json")}
    for file in wanted:
        there = f"/boot/{file}"
        if not os.path.exists(there) or not os.path.samefile(there, f"{folder}/{file}"):
            if os.path.exists(there + ".new"):
                os.remove(there + ".new")
            os.link(f"{folder}/{file}", there + ".new")
            os.rename(there + ".new", there)
    os.sync()
    boot_menu([f.removeprefix("vmlinuz-") for f in wanted if f.startswith("vmlinuz-")])
    os.sync()
    for file in os.listdir("/boot"):
        if file.startswith(("vmlinuz-", "initrd.img-")) and file not in wanted:
            os.remove(f"/boot/{file}")


def finish():
    """Runs after a start in which the initramfs put a restore point back."""
    name = next((w.split("=", 1)[1] for w in read("/proc/cmdline").split() if w.startswith("maxos.restore=")), "")
    if not name or not os.path.isdir(f"{BOOT}/{name}"):
        return
    with top() as t:
        for old in os.listdir(f"{t}/@points"):
            if not os.path.isdir(f"{BOOT}/{old}"):
                describe(old)
    boot_files(f"{BOOT}/{name}")
    write("/run/maxos/restored", name)
    run("maxos-update", "returned", name, check=False)


def main():
    parser = argparse.ArgumentParser(prog="maxos-restore", description="Restore points: earlier states of the system to go back to.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="show the restore points").add_argument("--json", action="store_true")
    p = sub.add_parser("create", help="make a restore point now")
    p.add_argument("title", nargs="?", default="My restore point")
    p.add_argument("--kind", default="manual", choices=["manual", "update", "app", "restore"])
    p.add_argument("--no-menu", action="store_true", help=argparse.SUPPRESS)
    sub.add_parser("to", help="go back to a restore point").add_argument("id")
    sub.add_parser("delete", help="remove a restore point").add_argument("id")
    sub.add_parser("finish")
    args = parser.parse_args()

    if args.command == "list":
        found = points()
        if args.json:
            return show({"available": bool(root_device()) and not is_live(), "points": found})
        if not root_device():
            return print("This system has no restore points.")
        for p in found:
            print(f"{p['id']}  {datetime.datetime.fromtimestamp(p['time']):%d %b %Y %H:%M}  {p['title']}")
        return None if found else print("There are no restore points yet.")
    if os.geteuid():
        os.execvp("pkexec", ["pkexec", "/usr/lib/maxos/admin", f"restore-{args.command}", *([args.title] if args.command == "create" else [args.id])])
    if args.command == "create":
        print(create(args.title, args.kind, not args.no_menu))
    elif args.command == "to":
        go_back(args.id)
        print("Restart the computer to use the earlier state.")
    elif args.command == "delete":
        delete(args.id)
        boot_menu()
    else:
        finish()

