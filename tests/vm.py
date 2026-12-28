# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs MaxOS in QEMU and drives it: keyboard, mouse, screenshots and commands.

Only image files are used as disks. Nothing here ever opens a physical drive.
"""
import base64
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time

KVM = os.access("/dev/kvm", os.R_OK | os.W_OK) and os.environ.get("MAXOS_TEST_ACCEL") != "tcg"
SLOW = float(os.environ.get("MAXOS_SLOW") or (1 if KVM else 12))  # how much longer everything may take on this computer
OVMF = "/usr/share/OVMF"
SECURE_FIRMWARE = "/var/cache/maxos/firmware/OVMF_CODE_4M.sb.fd"
KEYS = {
    " ": "spc", "-": "minus", "=": "equal", "[": "bracket_left", "]": "bracket_right",
    ";": "semicolon", "'": "apostrophe", "`": "grave_accent", "\\": "backslash",
    ",": "comma", ".": "dot", "/": "slash", "\n": "ret", "\t": "tab",
}
SHIFTED = {
    "!": "1", "@": "2", "#": "3", "$": "4", "%": "5", "^": "6", "&": "7", "*": "8",
    "(": "9", ")": "0", "_": "minus", "+": "equal", "{": "bracket_left",
    "}": "bracket_right", ":": "semicolon", '"': "apostrophe", "~": "grave_accent",
    "|": "backslash", "<": "comma", ">": "dot", "?": "slash",
}


class VMError(Exception):
    pass


def wait(seconds):
    """For things that can't be asked for, such as a menu that is drawn. A slow computer needs longer for that. Longer waits
    are for the clocks of the system itself, countdowns and timers, and those run at the same speed everywhere."""
    time.sleep(seconds * SLOW if seconds < 3 or not KVM else seconds)


def make_disk(path, size="40G"):
    if os.path.exists(path):
        os.remove(path)
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", path, size], check=True)
    return path


def overlay(base, path):
    """A copy-on-write copy of a disk image, so a test can't damage the original."""
    if os.path.exists(path):
        os.remove(path)
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2",
                    "-b", os.path.abspath(base), path], check=True)
    return path


class VM:
    touched = 0.0  # when the pointer was used last

    def __init__(self, name, disk=None, iso=None, firmware="uefi", memory=4096, cpus=4,
                 network=True, usb=None, extra_disks=(), display=(1920, 1080), gpu="virtio",
                 iso_as="cdrom", workdir=None, extra=(), sound=None, forward=(), nic=None, nvram=None, keyboard=True):
        self.name = name
        self.nvram = nvram  # what the firmware remembers, such as the order of the systems; from another computer's folder
        self.dir = workdir or os.path.join("/var/tmp/maxos-build/vm", name)
        os.makedirs(self.dir, exist_ok=True)
        self.disk, self.iso, self.firmware = disk, iso, firmware
        self.memory, self.cpus, self.network = memory, cpus, network
        self.usb, self.extra_disks, self.display = usb, list(extra_disks), display
        self.gpu, self.iso_as, self.extra, self.sound = gpu, iso_as, list(extra), sound
        self.forward, self.nic = list(forward), nic
        self.keyboard = keyboard  # without one it is a tablet
        self.proc = self.qmp = None
        self._buf = b""
        self.sock_dir = tempfile.mkdtemp(prefix="maxvm-")

    # --- life cycle -----------------------------------------------------
    def command(self):
        cmd = ["qemu-system-x86_64", "-name", self.name, "-cpu", "host" if KVM else "max",
               "-machine", f"q35,accel={'kvm' if KVM else 'tcg'},vmport=off" + ("" if self.keyboard else ",i8042=off"),
               "-smp", str(self.cpus), "-m", str(self.memory), "-nodefaults", "-display", "none",
               "-serial", "file:" + os.path.join(self.dir, "serial.log"),
               "-qmp", f"unix:{self.sock_dir}/qmp,server=on,wait=off",
               "-device", "virtio-rng-pci", "-device", "qemu-xhci,id=xhci",
               "-device", "usb-tablet,bus=xhci.0", *(["-device", "usb-kbd,bus=xhci.0"] if self.keyboard else []),
               "-device", "virtio-serial-pci",
               "-chardev", f"socket,path={self.sock_dir}/qga,server=on,wait=off,id=qga0",
               "-device", "virtserialport,chardev=qga0,name=org.qemu.guest_agent.0"]
        w, h = self.display
        cmd += {"virtio": ["-device", f"virtio-vga,xres={w},yres={h}"],
                "std": ["-device", f"VGA,vgamem_mb=64,xres={w},yres={h}"],
                "none": []}[self.gpu]

        if self.firmware in ("uefi", "uefi32", "secureboot"):
            code, base = f"{OVMF}/OVMF_CODE_4M.fd", "OVMF_VARS_4M.fd"
            if self.firmware == "uefi32":  # some tablets and small laptops with a 64-bit processor
                code, base = f"{OVMF}/OVMF32_CODE_4M.fd", "OVMF32_VARS_4M.fd"
            if self.firmware == "secureboot":
                # Enforces Secure Boot with Microsoft's keys, see firmware.sh
                subprocess.run(["bash", os.path.join(os.path.dirname(__file__), "firmware.sh")],
                               check=True)
                code, base = SECURE_FIRMWARE, "OVMF_VARS_4M.ms.fd"
            efivars = os.path.join(self.dir, self.firmware + "-vars.fd")
            if not os.path.exists(efivars):
                shutil.copy(self.nvram or os.path.join(OVMF, base), efivars)
            cmd += ["-drive", f"if=pflash,format=raw,unit=0,readonly=on,file={code}",
                    "-drive", f"if=pflash,format=raw,unit=1,file={efivars}"]

        index = 1
        if self.iso:
            cmd += ["-drive", f"if=none,id=iso,file={self.iso},format=raw,readonly=on"]
            if self.iso_as == "usb":
                cmd += ["-device", f"usb-storage,bus=xhci.0,drive=iso,removable=on,bootindex={index}"]
            else:
                cmd += ["-device", "virtio-scsi-pci,id=scsi0",
                        "-device", f"scsi-cd,bus=scsi0.0,drive=iso,bootindex={index}"]
            index += 1
        if self.disk:
            cmd += ["-drive", f"if=none,id=disk0,file={self.disk},format=qcow2,cache=writeback,discard=unmap",
                    "-device", f"virtio-blk-pci,drive=disk0,bootindex={index},serial=MAXOSDISK0"]
            index += 1
        for i, path in enumerate(self.extra_disks):
            fmt = "qcow2" if path.endswith(".qcow2") else "raw"
            cmd += ["-drive", f"if=none,id=extra{i},file={path},format={fmt}",
                    "-device", f"virtio-blk-pci,drive=extra{i},serial=EXTRA{i}"]
        if self.usb:
            fmt = "qcow2" if self.usb.endswith(".qcow2") else "raw"
            cmd += ["-drive", f"if=none,id=stick,file={self.usb},format={fmt}",
                    "-device", "usb-storage,bus=xhci.0,drive=stick,removable=on"]
        if self.nic:
            cmd += self.nic
        elif self.network:
            fwd = "".join(f",hostfwd=tcp:127.0.0.1:{h}-:{g}" for h, g in self.forward)
            cmd += ["-nic", "user,model=virtio-net-pci" + fwd]
        else:
            cmd += ["-nic", "none"]
        if self.sound:
            cmd += ["-audiodev", f"wav,id=snd,path={self.sound}"]
        else:
            cmd += ["-audiodev", "none,id=snd"]
        cmd += ["-device", "intel-hda", "-device", "hda-duplex,audiodev=snd"]
        return cmd + self.extra

    def start(self):
        serial = os.path.join(self.dir, "serial.log")
        if os.path.exists(serial):
            os.remove(serial)
        self.log = open(os.path.join(self.dir, "qemu.log"), "wb")
        self.started = time.time()
        self.proc = subprocess.Popen(self.command(), stdin=subprocess.DEVNULL,
                                     stdout=self.log, stderr=self.log)
        deadline = time.time() + 20
        while True:
            try:
                self.qmp = socket.socket(socket.AF_UNIX)
                self.qmp.connect(self.sock_dir + "/qmp")
                break
            except OSError:
                if self.proc.poll() is not None or time.time() > deadline:
                    raise VMError("QEMU did not start:\n" + self.qemu_log())
                time.sleep(0.05)
        self.qmp.settimeout(60)
        self._read_qmp()
        self.cmd("qmp_capabilities")
        return self

    def __enter__(self):
        return self.start()

    def __exit__(self, *_):
        self.kill()

    def qemu_log(self):
        with open(os.path.join(self.dir, "qemu.log"), errors="replace") as f:
            return f.read()

    def serial(self):
        try:
            with open(os.path.join(self.dir, "serial.log"), errors="replace") as f:
                return f.read()
        except FileNotFoundError:
            return ""

    def kill(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        shutil.rmtree(self.sock_dir, ignore_errors=True)

    def wait_off(self, timeout=90):
        try:
            self.proc.wait(timeout * SLOW)
            return True
        except subprocess.TimeoutExpired:
            return False

    def shutdown(self, timeout=60):
        """Ask the system to power off, the way the power button does."""
        self.cmd("system_powerdown")
        if not self.wait_off(timeout):
            self.kill()
            return False
        return True

    # --- QEMU monitor ---------------------------------------------------
    def _read_qmp(self):
        while b"\n" not in self._buf:
            chunk = self.qmp.recv(65536)
            if not chunk:
                raise VMError("QEMU closed the monitor connection")
            self._buf += chunk
        line, self._buf = self._buf.split(b"\n", 1)
        return json.loads(line)

    def cmd(self, name, **args):
        self.qmp.sendall(json.dumps({"execute": name, "arguments": args}).encode() + b"\n")
        while True:
            reply = self._read_qmp()
            if "return" in reply:
                return reply["return"]
            if "error" in reply:
                raise VMError(f"{name}: {reply['error']['desc']}")

    def screenshot(self, path):
        path = os.path.abspath(path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.cmd("screendump", filename=path, format="png")
        return path

    # --- input ----------------------------------------------------------
    def key(self, combo, hold=60):
        """Press a key or a combination such as 'ctrl-alt-t' or 'meta_l'."""
        keys = [{"type": "qcode", "data": k} for k in combo.split("-")]
        self.cmd("send-key", keys=keys, **{"hold-time": hold})
        time.sleep(hold / 1000 + 0.03)

    def type(self, text, delay=0.012):
        for ch in text:
            if ch in SHIFTED:
                self.key("shift-" + SHIFTED[ch], 12)
            elif ch in KEYS:
                self.key(KEYS[ch], 12)
            elif ch.isupper():
                self.key("shift-" + ch.lower(), 12)
            else:
                self.key(ch, 12)
            time.sleep(delay)

    def _events(self, *events):
        self.cmd("input-send-event", events=list(events))

    def move(self, x, y):
        w, h = self.display
        place = ({"type": "abs", "data": {"axis": "x", "value": int(x * 32767 / (w - 1))}},
                 {"type": "abs", "data": {"axis": "y", "value": int(y * 32767 / (h - 1))}})
        if time.time() - self.touched > 1.5:  # the pretend pointer sleeps after two quiet seconds and can lose what wakes it
            self._events(*place)
            time.sleep(0.3)
        self._events(*place)
        self.touched = time.time()
        time.sleep(0.03)

    def button(self, name="left", down=True):
        self._events({"type": "btn", "data": {"button": name, "down": down}})
        time.sleep(0.03)

    def click(self, x, y, button="left", count=1):
        self.move(x, y)
        time.sleep(0.12)  # the movement must not come after the click
        for _ in range(count):
            self.button(button, True)
            self.button(button, False)
            time.sleep(0.05)

    def double_click(self, x, y):
        self.click(x, y, count=2)

    def drag(self, x1, y1, x2, y2, steps=20, hold=0.0):
        self.move(x1, y1)
        self.button("left", True)
        time.sleep(0.05)  # QEMU would put the first movement into the same report as the button
        for i in range(1, steps + 1):
            self.move(x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps)
        time.sleep(hold)
        self.button("left", False)

    def scroll(self, x, y, clicks):
        self.move(x, y)
        name = "wheel-down" if clicks > 0 else "wheel-up"
        for _ in range(abs(clicks)):
            self.button(name, True)
            self.button(name, False)

    # --- commands inside the guest --------------------------------------
    def _agent(self, name, timeout=10, **args):
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(timeout)
            s.connect(self.sock_dir + "/qga")
            token = int(time.time() * 1000) & 0x7FFFFFFF
            s.sendall(b"\xff" + json.dumps({"execute": "guest-sync-delimited",
                                             "arguments": {"id": token}}).encode() + b"\n")
            buf = b""
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    raise VMError("guest agent closed the connection")
                buf += chunk
                if b"\xff" in buf and b"\n" in buf.split(b"\xff")[-1]:
                    if json.loads(buf.split(b"\xff")[-1]).get("return") == token:
                        break
            s.sendall(json.dumps({"execute": name, "arguments": args}).encode() + b"\n")
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(1 << 20)
                if not chunk:
                    raise VMError("guest agent closed the connection")
                buf += chunk
        reply = json.loads(buf)
        if "error" in reply:
            raise VMError(f"guest agent: {reply['error']['desc']}")
        return reply["return"]

    def has_agent(self):
        try:
            self._agent("guest-ping", timeout=1)
            return True
        except (OSError, ValueError, VMError):
            return False

    def wait_agent(self, timeout=180):
        deadline = time.time() + timeout * SLOW
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise VMError("the virtual machine stopped:\n" + self.qemu_log())
            try:
                self._agent("guest-ping", timeout=2)
                return time.time() - self.started
            except (OSError, ValueError, VMError):
                time.sleep(0.25)
        raise VMError(f"no answer from the guest after {timeout} seconds")

    def run(self, script, user=None, timeout=120, check=False, stdin=None):
        """Run a shell script in the guest as root, or as USER inside their session."""
        if user:
            uid = self.uid(user)
            setup = (f"export XDG_RUNTIME_DIR=/run/user/{uid} HOME=$(getent passwd {user} | cut -d: -f6) "
                     f"USER={user} LOGNAME={user} LANG=en_US.UTF-8 "
                     f"DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/{uid}/bus\n"
                     "eval \"$(systemctl --user show-environment 2>/dev/null | grep -E "
                     "'^(WAYLAND_DISPLAY|DISPLAY|XDG_[A-Z_]*|QT_[A-Z_]*|GTK_[A-Z_]*|MAXOS_[A-Z_]*)=' | sed 's/^/export /')\"\n"
                     'cd "$HOME"\n')
            args = ["/usr/sbin/runuser", "-u", user, "--", "/bin/bash", "-c", setup + script]
        else:
            args = ["/bin/bash", "-lc", script]
        req = {"path": args[0], "arg": args[1:], "capture-output": True}
        if stdin is not None:
            req["input-data"] = base64.b64encode(stdin.encode()).decode()
        pid = self._agent("guest-exec", **req)["pid"]
        deadline = time.time() + timeout * SLOW
        delay = 0.02
        while True:
            status = self._agent("guest-exec-status", pid=pid, timeout=30)
            if status["exited"]:
                break
            if time.time() > deadline:
                raise VMError(f"timed out after {timeout}s: {script[:120]}")
            time.sleep(delay)
            delay = min(delay * 1.5, 0.5)
        out = base64.b64decode(status.get("out-data", "")).decode(errors="replace")
        err = base64.b64decode(status.get("err-data", "")).decode(errors="replace")
        rc = status.get("exitcode", 128 + status.get("signal", 0))
        if check and rc:
            raise VMError(f"command failed ({rc}): {script[:200]}\n{out[-2000:]}{err[-2000:]}")
        return rc, out, err

    def uid(self, user):
        return self.run(f"id -u {user}")[1].strip()

    def push(self, local, remote, mode=0o644):
        """Copy a file into the guest."""
        handle = self._agent("guest-file-open", path=remote, mode="wb")
        try:
            with open(local, "rb") as f:
                while chunk := f.read(1 << 20):
                    self._agent("guest-file-write", timeout=60, handle=handle,
                                **{"buf-b64": base64.b64encode(chunk).decode()})
        finally:
            self._agent("guest-file-close", handle=handle)
        self.run(f"chmod {mode:o} '{remote}'")

    def pull(self, remote, local):
        handle = self._agent("guest-file-open", path=remote, mode="rb")
        try:
            with open(local, "wb") as f:
                while True:
                    part = self._agent("guest-file-read", timeout=60, handle=handle, count=1 << 20)
                    f.write(base64.b64decode(part["buf-b64"]))
                    if part["eof"]:
                        break
        finally:
            self._agent("guest-file-close", handle=handle)
