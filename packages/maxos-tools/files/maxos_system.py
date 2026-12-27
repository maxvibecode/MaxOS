# SPDX-License-Identifier: GPL-3.0-or-later
"""Things the MaxOS system tools share."""
import contextlib
import json
import os
import pwd
import re
import subprocess
import sys
import tempfile
import time

CONFIG = "/etc/maxos"
STATE = "/var/lib/maxos"


def run(*command, check=True, quiet=False, **options):
    """Runs a program and returns what it printed."""
    result = subprocess.run([str(c) for c in command], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", **options)
    if check and result.returncode:
        message = result.stderr.strip() or result.stdout.strip() or f"{command[0]} failed"
        if quiet:
            message = message.splitlines()[-1]
        fail(message)
    return result.stdout


def ok(*command):
    return subprocess.run([str(c) for c in command], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def fail(message, code=1):
    print(message, file=sys.stderr)
    sys.exit(code)


def show(value):
    print(json.dumps(value, ensure_ascii=False), flush=True)


def progress(part, text):
    show({"part": round(part, 4), "text": text})


def read(path, otherwise=""):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return otherwise


def write(path, text, mode=0o644):
    """Replaces a file in one step, so that a power cut never leaves half of it."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(path + ".new", mode)
    os.rename(path + ".new", path)


def settings(path):
    """KEY=VALUE lines of a file, sections ignored."""
    return dict(line.split("=", 1) for line in read(path).splitlines() if re.match(r"^\w+=", line))


def set_value(path, key, value, section=None):
    lines = read(path, f"[{section}]\n" if section else "").splitlines()
    lines = [line for line in lines if not line.startswith(key + "=")]
    if value is not None and value != "":
        at = lines.index(f"[{section}]") + 1 if section and f"[{section}]" in lines else len(lines)
        lines.insert(at, f"{key}={value}")
    write(path, "\n".join(lines) + "\n")


def people():
    """Accounts of real people."""
    return [p for p in pwd.getpwall() if 1000 <= p.pw_uid < 60000 and not p.pw_shell.endswith(("nologin", "false"))]


def boot_menu(kernels=()):
    """Writes the boot menu in one step. update-grub empties the old file before it writes the
    new one, and a power cut in between would leave a computer that doesn't start. With a
    list of kernels it only shows those, so that the others can be deleted afterwards."""
    now_ = "/boot/grub/grub.cfg"
    fresh = now_ + ".maxos"
    if os.path.exists(now_) and ok("env", "MAXOS_KERNELS=" + " ".join(kernels), "grub-mkconfig", "-o", fresh) and ok("grub-script-check", fresh) and "maxos_started" in read(fresh):
        with open(fresh, "rb+") as f:
            os.fsync(f.fileno())
        os.rename(fresh, now_)
        return True
    return False


def is_live():
    return "boot=live" in read("/proc/cmdline")


def now():
    return int(time.time())


# ---------------------------------------------------------------- The Btrfs disk of the system

def root_device():
    """The Btrfs file system the system runs from, or None."""
    fields = run("findmnt", "-no", "FSTYPE,SOURCE,FSROOT", "/").split()
    if len(fields) < 3 or fields[0] != "btrfs" or fields[2] != "/@":
        return None
    return fields[1].split("[")[0]


@contextlib.contextmanager
def top():
    """The whole file system with all its subvolumes, mounted for a moment."""
    device = root_device()
    if not device:
        fail("This system has no restore points: it does not run from a Btrfs disk set up by MaxOS.")
    folder = tempfile.mkdtemp(prefix="maxos-top-", dir="/run")
    run("mount", "-t", "btrfs", "-o", "subvolid=5,noatime", device, folder)
    try:
        yield folder
    finally:
        run("umount", folder)
        os.rmdir(folder)
