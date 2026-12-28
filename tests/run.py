#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The automated test of MaxOS: starts the ISO in virtual machines, installs it
through its own screens, restarts, signs in and looks at the result.

    run.py [ISO] [SCENARIO...] [--out DIR] [--jobs N]

Without a scenario all of them run. Needs /dev/kvm. Only image files are used as disks.
"""
import argparse
import concurrent.futures
import glob
import json
import os
import re
import shutil
import sys
import time
import traceback

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from vm import SLOW, VM, VMError, make_disk, wait  # noqa: E402

WORK = "/var/tmp/maxos-build/test"
PASSWORD = "secret12"
# On a German keyboard Y and Z have changed places, so the keys to press for the
# passphrase differ from its letters
PASSPHRASE, PASSPHRASE_KEYS = "crazy yellow horse", "crayz zellow horse"


class Failed(Exception):
    pass


class Scenario:
    """One installation, from the menu of the USB drive to the desktop of the new system."""

    def __init__(self, name, args):
        self.name, self.out = name, os.path.join(args.out, name)
        self.iso, self.args = args.iso, args
        self.checks, self.numbers, self.vm = [], {}, None
        self.options = SCENARIOS[name]
        self.disk = f"{WORK}/{name}.qcow2"
        self.second = [f"{WORK}/{name}-2.qcow2"] if self.options.get("second") else []
        self.last = ""

    # --- small helpers ---
    def say(self, text):
        print(f"[{self.name}] {text}", flush=True)

    def check(self, what, good, detail=""):
        self.checks.append({"what": what, "ok": bool(good), "detail": str(detail).strip()[:600]})
        self.say(f"{'ok  ' if good else 'FAIL'} {what}" + (f": {str(detail).strip()[:200]}" if detail and not good else ""))
        return good

    def shot(self, name):
        self.vm.screenshot(f"{self.out}/{name}.png")

    def sh(self, script, user=None, timeout=60):
        return self.vm.run(script, user=user, timeout=timeout)[1].strip()

    def until(self, what, test, timeout, pause=0.3):
        start, timeout = time.time(), timeout * SLOW
        while time.time() - start < timeout:
            try:
                if test():
                    return time.time() - start
            except (OSError, ValueError, VMError):
                pass
            time.sleep(pause)
        self.shot("stuck")
        raise Failed(f"{what} did not happen within {timeout:.0f} seconds. {self.last}")

    def status(self, app, user):
        self.last = self.sh(f"busctl --user call org.maxos.{app} / org.maxos.App Status 2>/dev/null", user=user)
        return self.last.partition('"')[2].rstrip('"')

    def page(self, name, timeout=30):
        self.until(f"The page {name}", lambda: self.status("Installer", "live").startswith(name + " ready"), timeout)
        wait(0.5)

    def type(self, text, enter=True):
        self.vm.type(text)
        if enter:
            wait(0.15)
            self.vm.key("ret")
        wait(0.25)

    def start(self, **more):
        self.vm = VM(f"test-{self.name}", disk=self.disk, extra_disks=self.second, firmware=self.options["firmware"], memory=self.options.get("memory", 4096), workdir=f"{WORK}/{self.name}", **more)
        self.vm.start()

    # --- the parts ---
    def install(self):
        make_disk(self.disk, self.options.get("size", "25G"))
        for disk in self.second:
            make_disk(disk, self.options["second"])
        shutil.rmtree(f"{WORK}/{self.name}", ignore_errors=True)
        self.start(iso=self.iso, iso_as=self.options.get("iso_as", "cdrom"), network=not self.options.get("offline"), extra=["-no-reboot"])
        self.start_menu("1-usb-menu")
        chosen = time.time()
        self.vm.wait_agent(120)
        self.until("The live desktop", lambda: self.sh("test -e /run/user/1000/maxos-ready && echo yes") == "yes", 60)
        self.numbers["live desktop after the menu (s)"] = round(time.time() - chosen, 1)
        self.until("The Welcome window", lambda: self.status("Welcome", "live") == "WelcomeLive", 30)
        wait(1)
        self.shot("2-live-desktop")
        self.check("The USB drive opens a live desktop with a Welcome window", True)
        self.firmware_calls()
        if self.options.get("windows") or self.options.get("linux"):
            script = "windows-disk.sh" if self.options.get("windows") else "linux-disk.sh"
            self.vm.push(f"{HERE}/{script}", f"/tmp/{script}", 0o755)
            code, out, err = self.vm.run(f"/tmp/{script} /dev/vda {self.options.get('windows', '')}", timeout=120)
            if code:
                raise Failed("The disk with another system could not be made: " + out + err)
        if self.second:
            self.other = self.sh(OTHER)
            wish = json.dumps({"mode": "erase", "disk": "/dev/vdb", "computer": "test", "user": {"name": "alex", "full": "", "password": PASSWORD}})
            facts = json.loads(self.sh(f"echo '{wish}' | maxos-install explain -").splitlines()[-1])
            self.check("Erasing the drive that Windows starts from comes with a warning", [w["other"] for w in facts.get("stops", [])] == [True], facts)
            lost = [w["title"] for w in facts.get("lost", [])]
            self.check("A Linux on Btrfs is called by its name", "Another Linux" in lost and "Games" in lost, lost)
        self.vm.key("ret")  # "Install MaxOS" is chosen beforehand
        self.page("InstLanguage")
        self.shot("3-language")
        if self.options.get("answers"):
            answers = json.dumps(self.options["answers"])
            self.sh(f"maxos-installer --answers '{answers}'", user="live")
            wait(0.5)
        self.vm.key("ret")
        if self.options.get("refuses"):
            self.until("The page InstDrive", lambda: self.status("Installer", "live").startswith("InstDrive ") and len(self.last.split()) >= 5, 60)
            wait(0.5)
            self.shot("4-drive")
            wanted = f"InstDrive waiting none {self.options['refuses']}"
            self.check("Windows is not touched, and nothing is chosen beforehand", self.status("Installer", "live") == wanted, self.last)
            return False
        self.page("InstDrive", 60)
        self.shot("4-drive")
        self.vm.key("ret")
        self.until("The page InstYou", lambda: self.status("Installer", "live").startswith("InstYou"), 20)
        wait(0.8)
        self.type("Alex Kim")
        self.vm.key("ret")
        self.type(PASSWORD)
        self.type(PASSWORD, enter=False)
        wait(0.3)
        self.shot("5-account")
        if self.options.get("back"):  # somebody has another look at the page before: what was typed stays
            self.vm.key("alt-left")
            self.page("InstDrive")
            self.vm.key("ret")
            self.until("The page InstYou again", lambda: self.status("Installer", "live").startswith("InstYou"), 20)
            wait(0.8)
            self.check("Going back keeps the account", self.status("Installer", "live") == "InstYou ready", self.last)
            for _ in range(3):  # from the name to the repeated password
                self.vm.key("ret")
        self.vm.key("ret")
        self.vm.key("ret")
        self.page("InstCheck")
        wait(1.5)
        self.shot("6-check")
        self.vm.key("ret")
        wait(0.8)
        self.shot("7-question")
        if self.options.get("erases"):  # the safe answer is chosen beforehand
            self.vm.key("tab")
        self.vm.key("ret")
        began = time.time()
        self.until("The installation", lambda: self.status("Installer", "live").startswith("InstWork"), 20)
        wait(5)
        self.shot("8-installing")
        self.until("The end of the installation", lambda: self.status("Installer", "live").startswith("InstDone") or self.sh("tail -n 1 /var/log/maxos-install.log | grep -c 'failed\\|stopped'") == "1", 400, 1)
        wait(0.7)
        self.shot("9-installed")
        self.numbers["installation (s)"] = round(time.time() - began, 1)
        done = self.status("Installer", "live").startswith("InstDone")
        self.check("MaxOS installs through its own screens", done, self.sh("tail -n 5 /var/log/maxos-install.log"))
        if not done:
            raise Failed("The installation failed")
        self.vm.key("ret")  # Restart now
        if not self.vm.wait_off(60):
            self.shot("stuck")
            raise Failed("The computer did not restart after the installation")
        self.vm.kill()
        return True

    def passphrase(self):
        """Fills the password field of an encrypted disk as soon as it is on the screen"""
        def field():
            self.shot("10-passphrase")
            with Image.open(f"{self.out}/10-passphrase.png") as picture:
                w, h = picture.size
                edge = picture.convert("RGB").crop((w // 2 - 150, h // 2 + 72, w // 2 + 150, h // 2 + 73))
                return sum(blue > 90 for _, _, blue in edge.getdata()) > 200
        self.until("The question for the password of the disk", field, 60, 0.7)
        wait(2)  # a USB keyboard is ready a little later than the screen
        self.type(PASSPHRASE_KEYS)
        wait(1)

    def first_start(self):
        self.start()
        if self.options.get("windows"):
            self.start_menu("10-menu")
        chosen = time.time()
        if "passphrase" in self.options.get("answers", {}):
            self.passphrase()
        self.vm.wait_agent(120)
        self.sign_in_screen()
        wait(1)
        self.numbers["sign-in screen after power-on (s)"] = round(time.time() - chosen, 1)
        self.shot("11-sign-in")
        self.sign_in()
        self.until("The first Welcome window", lambda: self.status("Welcome", "alex") == "WelcomeLook", 20)
        wait(1)
        self.shot("12-desktop")
        self.look()

    def sign_in_screen(self, timeout=60):
        """Waits until it can be seen, because keys pressed before that are lost"""
        self.until("The sign-in screen", lambda: self.sh("test -e /run/user/$(id -u _greetd)/maxos-ready && pgrep -f maxos-greeter"), timeout)

    def sign_in(self):
        self.type(PASSWORD)
        self.until("The desktop", lambda: self.sh("test -e /run/user/1000/maxos-ready && echo yes") == "yes", 40)

    def firmware_calls(self):
        """32-bit firmware can't be called with memory above 4 GB: six of ten starts crashed (27 December 2026)."""
        if self.options["firmware"] == "uefi32":
            line = self.sh("cat /proc/cmdline")
            self.check("Runs without calling the 32-bit firmware", "efi=noruntime" in line, line)

    def look(self):
        """What the installed system looks like from the inside."""
        firmware = "UEFI" if self.sh("test -d /sys/firmware/efi && echo yes") else "BIOS"
        self.check(f"Started with {'BIOS' if self.options['firmware'] == 'bios' else 'UEFI'} firmware", (firmware == "BIOS") == (self.options["firmware"] == "bios"), firmware)
        self.firmware_calls()
        if self.options["firmware"] == "secureboot":
            state = self.sh("mokutil --sb-state; cat /sys/kernel/security/lockdown")
            self.check("Secure Boot is on and enforced", "SecureBoot enabled" in state and "[integrity]" in state, state)
        root = self.sh("findmnt -no SOURCE,FSTYPE /")
        self.check("Runs from its own disk", "/dev/vda" in root or "/dev/mapper/maxos" in root, root)
        self.check("The new account uses the MaxOS desktop", self.sh("pgrep -u alex -x 'maxwm|maxwm-lite' && pgrep -u alex -f maxos-shell"))
        failed = self.sh("systemctl --failed --no-legend --plain; systemctl --user -M alex@ --failed --no-legend --plain")
        self.check("No service failed", not failed, failed)
        gone = self.sh("dpkg-query -W -f '${Package} ${db:Status-Abbrev}\\n' maxos-installer maxos-live live-boot 2>/dev/null | grep ' ii'")
        self.check("The installer is gone from the installed system", not gone, gone)
        if "passphrase" in self.options.get("answers", {}):
            state = self.sh("cryptsetup status maxos | grep -E 'type|cipher'; lsblk -no FSTYPE /dev/vda4")
            self.check("The disk is encrypted", "LUKS2" in state and "crypto_LUKS" in state, state)
        if self.options.get("windows"):
            place = "/dev/vda3" if self.options["windows"].startswith("gpt") else "/dev/vda2"
            state = self.sh(f"mkdir -p /tmp/w && mount -t ntfs-3g -o ro {place} /tmp/w && cd /tmp/w && sha256sum -c Users/Alex/sums; cd /; umount /tmp/w; grep -c 'id other-Windows' /boot/grub/grub.cfg")
            self.check("The files of Windows are intact after making it smaller", state.count(": OK") == 2, state)
            self.check("The boot menu offers Windows", state.endswith("1"), state)
        if self.second:
            self.check("The other drive is as it was", self.other and self.sh(OTHER) == self.other, self.sh("lsblk -no NAME,SIZE,FSTYPE /dev/vdb"))
            state = self.sh("ls /boot/efi >/dev/null; findmnt -no SOURCE -t vfat /boot/efi")
            self.check("MaxOS starts from its own drive", state.startswith("/dev/vda"), state)
        if self.options.get("linux"):
            state = self.sh("cat /home/alex/Documents/letter.txt; stat -c %U /home/alex/Documents/letter.txt; findmnt -no SOURCE,FSTYPE /home; findmnt -no FSTYPE /; lsblk -nro PARTTYPENAME /dev/vda | grep -c EFI")
            self.check("The partition with personal files is kept and used", state.split() == ["My", "letter", "alex", "/dev/vda3", "ext4", "ext4", "1"], state)
        self.numbers["start (systemd-analyze)"] = self.sh("systemd-analyze | head -n 1")
        memory = re.search(r"Mem:\s+\d+\s+(\d+)", self.sh("free -m"))
        self.numbers["memory in use after signing in (MB)"] = int(memory[1])

    def commands(self):
        """The terminal takes the commands of both worlds."""
        for file in ("hundred.py", "type.py"):
            self.vm.push(f"{HERE}/../packages/maxos-terminal/test/{file}", f"/tmp/{file}", 0o755)
        code, out, trouble = self.vm.run("python3 /tmp/hundred.py", user="alex", timeout=300)
        for name, wanted in (("Linux", 50), ("Windows", 50)):
            found = re.search(rf"== {name}: (\d+) of (\d+)", out)
            self.check(f"{wanted} {name} commands work in the terminal", found and int(found[1]) == int(found[2]) >= wanted, out[-3000:] + trouble[-500:])
        self.check("Both kinds work together in one line", code == 0, out[-3000:])

    def go_back(self):
        """Break the system completely, then undo it from the boot menu."""
        self.sh("echo good > /etc/maxos-test; maxos-restore create 'Before the update' --kind update; echo bad > /etc/maxos-test; echo kept > /home/alex/kept.txt; rm /usr/lib/systemd/systemd; sync")
        self.vm.cmd("system_reset")
        self.until("The restart after the failure", lambda: "Kernel panic" in self.vm.serial() or self.menu_shows(), 60)
        wait(1.5)
        self.shot("13-failed-start")
        self.vm.key("down")
        self.vm.key("ret")
        wait(1)
        self.shot("14-restore-points")
        self.vm.key("ret")
        wait(2)
        self.vm.wait_agent(90)
        self.sign_in_screen()
        wait(2)
        self.shot("15-restored")
        state = self.sh("cat /etc/maxos-test /home/alex/kept.txt; test -x /usr/lib/systemd/systemd && echo whole")
        self.check("A broken system is undone from the boot menu, personal files stay", state.split() == ["good", "kept", "whole"], state)
        wait(25)  # the note that this start was good
        self.sign_in()
        self.check("The boot menu hides again after a good start", "maxos_started" not in self.sh("grub-editenv - list"))
        # The same from the running system, as Settings does it
        before = self.sh("cat /proc/sys/kernel/random/boot_id")
        # The answer has to come back before the machine restarts
        self.sh("maxos-restore to $(maxos-restore create 'Before a change'); echo bad > /etc/maxos-test; sync; systemd-run --quiet --on-active=1 systemctl reboot")
        self.until("The restart", lambda: self.sh("cat /proc/sys/kernel/random/boot_id", timeout=5) not in ("", before), 90)
        self.sign_in_screen()
        state = self.sh("cat /etc/maxos-test /home/alex/kept.txt; findmnt -no FSROOT /")
        self.check("Going back from the running system works as well", state.split() == ["good", "kept", "/@"], state)
        wait(2)
        self.sign_in()
        self.look()

    def start_menu(self, picture):
        """The menu starts by itself after some seconds, and later the same key would press a button of the desktop.
        So the key is only pressed when the menu is really there."""
        start = time.time()
        while time.time() - start < 40 * SLOW and not self.vm.has_agent():
            if self.menu_shows():
                self.vm.key("ret")
                shutil.copy(f"{WORK}/{self.name}/look.png", f"{self.out}/{picture}.png")
                return
            time.sleep(0.25)
        self.shot(picture)

    def menu_shows(self):
        """The failed system restarts by itself and the menu waits. Its picture stops changing."""
        import hashlib
        from PIL import Image
        path = f"{WORK}/{self.name}/look.png"
        self.vm.screenshot(path)
        picture = Image.open(path).convert("RGB")
        w, h = picture.size
        # The selected line of the menu is blue and wide, and the rest is not blue as on the sign-in screen
        line = [picture.getpixel((int(w / 2 + dx), int(h / 2 + dy))) for dx in (-150, 0, 150) for dy in range(-120, 60, 6)]
        self.last = hashlib.sha1(picture.tobytes()).hexdigest()
        return 9 <= sum(1 for r, g, b in line if b > 100 and b > r * 1.3) <= 45

    def save_log(self):
        """What the computer itself has to say about a failure."""
        try:
            log = self.vm.run("systemctl --failed --no-legend --plain; cat /proc/cmdline /run/greetd/config.toml; journalctl -b --no-pager -o short-monotonic", timeout=20)[1]
            with open(f"{self.out}/journal.txt", "w", encoding="utf-8") as f:
                f.write(log)
            self.say(f"The computer's log is in {self.out}/journal.txt")
        except Exception:  # noqa: BLE001 - it may not answer any more
            pass

    def run(self):
        os.makedirs(self.out, exist_ok=True)
        began, error = time.time(), ""
        try:
            installed = self.install()
            if installed:
                self.first_start()
            if installed and self.options.get("commands"):
                self.commands()
            if installed and self.options.get("restore"):
                self.go_back()
        except Exception as problem:  # noqa: BLE001 - every problem becomes part of the report
            error = str(problem) or type(problem).__name__
            self.check("The test reached its end", False, error)
            if not isinstance(problem, (Failed, VMError)):
                traceback.print_exc()
            self.save_log()
        finally:
            if self.vm:
                try:
                    self.shot("last")
                except Exception:  # noqa: BLE001
                    pass
                self.vm.kill()
        good = all(c["ok"] for c in self.checks)
        if good and not self.args.keep:
            for disk in (self.disk, *self.second):
                os.remove(disk)
        self.say(f"{'PASSED' if good else 'FAILED'} in {time.time() - began:.0f} s")
        return {"scenario": self.name, "about": self.options["about"], "ok": good, "seconds": round(time.time() - began), "checks": self.checks, "numbers": self.numbers, "error": error}


OTHER = "sfdisk -d /dev/vdb; sha256sum /dev/vdb1 /dev/vdb4"  # whether another drive has changed

SCENARIOS = {
    "secureboot": {"about": "UEFI with Secure Boot on, whole drive, then undoing a broken update", "firmware": "secureboot", "restore": True},
    "bios": {"about": "BIOS, whole drive, without internet", "firmware": "bios", "offline": True},
    "encrypted": {"about": "UEFI, whole drive with encryption and a German keyboard, from a USB drive; then the hundred commands", "firmware": "uefi", "iso_as": "usb", "answers": {"encrypt": True, "passphrase": PASSPHRASE, "keyboard": "de"}, "commands": True},
    "beside": {"about": "UEFI, beside Windows", "firmware": "uefi", "size": "60G", "windows": "gpt"},
    "two-drives": {"about": "UEFI with Secure Boot on, beside Windows whose start files are on another drive", "firmware": "secureboot", "size": "60G", "windows": "away", "second": "24G"},
    "beside-bios": {"about": "BIOS, beside Windows on an old partition table", "firmware": "bios", "size": "60G", "windows": "mbr"},
    "by-hand": {"about": "UEFI, disk set up by hand: replaces an older Linux, keeps its personal files, ext4", "firmware": "uefi", "size": "50G", "linux": True, "erases": True,
                "answers": {"mode": "manual", "replace": "/dev/vda2", "home": "/dev/vda3", "efi": "/dev/vda1", "filesystem": "ext4"}},
    "asleep": {"about": "UEFI, Windows was hibernated: refuses to change it", "firmware": "uefi", "size": "50G", "windows": "gpt asleep", "refuses": "asleep"},
    "bitlocker": {"about": "UEFI, Windows is locked with BitLocker: refuses to change it", "firmware": "uefi", "size": "50G", "windows": "gpt bitlocker", "refuses": "bitlocker"},
    "tablet": {"about": "32-bit UEFI, as in some tablets and small laptops with a 64-bit processor", "firmware": "uefi32", "iso_as": "usb", "offline": True},
    "small": {"about": "BIOS, 2 GB of memory and a 20 GB drive; goes back once", "firmware": "bios", "size": "20G", "memory": 2048, "back": True},
}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("names", nargs="*", metavar="ISO or SCENARIO", help="scenarios: " + ", ".join(SCENARIOS))
    p.add_argument("--out", default=os.path.join(os.path.dirname(HERE), "out", "test"))
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--keep", action="store_true", help="keep the disk images")
    args = p.parse_args()
    args.iso = next((n for n in args.names if n.endswith(".iso")), None) or max(glob.glob(os.path.join(os.path.dirname(HERE), "out", "*.iso")), key=os.path.getmtime, default=None)
    if not args.iso:
        sys.exit("There is no ISO. Build one first: ./build.sh")
    names = list(dict.fromkeys(n for n in args.names if n in SCENARIOS)) or list(SCENARIOS)  # each has its own disk
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(args.out, exist_ok=True)
    print(f"Testing {args.iso}: {', '.join(names)}", flush=True)
    began = time.time()
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        results = list(pool.map(lambda n: Scenario(n, args).run(), names))
    with open(os.path.join(args.out, "report.json"), "w", encoding="utf-8") as f:
        json.dump({"iso": os.path.basename(args.iso), "seconds": round(time.time() - began), "results": results}, f, indent=2)
    print()
    for r in results:
        print(f"{'PASSED' if r['ok'] else 'FAILED'}  {r['scenario']:<12} {r['about']}")
        for c in r["checks"]:
            if not c["ok"]:
                print(f"        FAIL {c['what']}: {c['detail']}")
        for key, value in r["numbers"].items():
            print(f"        {key}: {value}")
    sys.exit(0 if all(r["ok"] for r in results) else 1)


if __name__ == "__main__":
    main()
