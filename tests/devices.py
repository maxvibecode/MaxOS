#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests what MaxOS does with devices: battery, lid, Wi-Fi, printer, Bluetooth, camera, controller and so on.

    devices.py DISK [SCENARIO...] [--out DIR] [--jobs N]

DISK is an installed MaxOS (tests/idle.py and tests/run.py --keep leave one). It isn't changed. The devices don't
exist: the Linux kernel, QEMU and the files in guest/ pretend them. The test uses MaxOS like a person does, with
pointer and keyboard, and reads the screen. Needs /dev/kvm, iasl, tesseract, mkfs.exfat and btvirt.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from person import WORK, Person, main  # noqa: E402
from run import PASSWORD  # noqa: E402
from vm import wait  # noqa: E402

BTVIRT = "/usr/bin/btvirt"  # pretends Bluetooth adapters (Debian: bluez-test-tools)


def bitlocker():
    """Drives that a real Windows encrypted. They come from the tests of cryptsetup."""
    folder, source = "/var/cache/maxos/bitlocker", "https://deb.debian.org/debian/pool/main/c/cryptsetup/cryptsetup_2.7.5.orig.tar.gz"
    if not os.path.exists(folder + "/bitlk-images/images.conf"):
        os.makedirs(folder, exist_ok=True)
        subprocess.run(f"curl -sSfL --retry 3 {source} | tar -xzO cryptsetup-2.7.5/tests/bitlk-images.tar.xz | tar -xJ -C {folder}", shell=True, check=True)
    return folder + "/bitlk-images"


class Devices(Person):
    """One computer and the devices it gets"""
    SCENARIOS = {
        "empty": {"about": "A laptop whose battery runs out", "laptop": True},
        "power": {"about": "A laptop: battery, cable, power button, lid, sleep", "laptop": True, "firmware": "bios", "gpu": "std"},  # QEMU's UEFI can't sleep, and its virtio card forgets its pictures
        "wireless": {"about": "Wi-Fi with a password and hidden, a printer in the network"},
        "bluetooth": {"about": "Bluetooth is plugged in while somebody works, and a phone is paired"},
        "shared": {"about": "A second computer opens folders of this one and signs in"},
        "touchpad": {"about": "Swiping with three and four fingers on a touchpad"},
        "tablet": {"about": "A computer with a touch screen and no keyboard"},
        "plugged": {"about": "Phone, headset, USB drive, camera, controller, touch screen, sharing the screen"},
    }

    def machine(self):
        if self.options.get("laptop"):
            subprocess.run(["iasl", "-p", f"{WORK}/{self.name}/laptop", os.path.join(HERE, "laptop.asl")], check=True, stdout=subprocess.DEVNULL)
            return {"extra": ["-acpitable", f"file={WORK}/{self.name}/laptop.aml", "-global", "ICH9-LPC.disable_s3=0"]}
        if self.name == "tablet":
            return {"extra": ["-device", "virtio-multitouch-pci"], "keyboard": False}
        if self.name == "plugged":
            os.makedirs(f"{WORK}/{self.name}/phone/Pictures", exist_ok=True)
            return {"extra": ["-device", f"usb-mtp,bus=xhci.0,rootdir={WORK}/{self.name}/phone,desc=Pretend phone", "-device", "usb-audio,bus=xhci.0,audiodev=snd",
                              "-device", "virtio-multitouch-pci"]}
        return {}

    # --- a touchpad ---
    def touchpad(self):
        self.give("pretend.py")
        self.sh("modprobe uinput")
        self.background("python3 /root/pretend.py touchpad")
        self.until("The touchpad", lambda: self.sh("test -p /run/touchpad && echo yes") == "yes", 10, 0.3)
        for program in ("Settings", "Calculator", "Files"):
            self.app(f"org.maxos.{program}")

        def swipe(fingers, way):
            self.sh(f"echo {fingers} {way} > /run/touchpad")
            wait(1.1)
            return self.front()
        swipe(3, "up")
        self.picture("three fingers up")
        self.check("Three fingers up shows all windows", self.shell()["open"] == "tasks", self.shell())
        swipe(3, "down")
        self.check("Down closes that again", self.shell()["open"] == "" and self.front() == "org.maxos.Files", self.shell())
        self.check("Once more down shows the desktop", swipe(3, "down") == "", self.shell())
        self.picture("three fingers down")
        self.check("And up brings the windows back", swipe(3, "up") == "org.maxos.Files", self.shell())
        self.check("Three fingers sideways go to the next window", swipe(3, "right") == "org.maxos.Calculator", self.shell())
        self.check("Four fingers sideways go to the next desktop and back", swipe(4, "left") == "" and swipe(4, "right") == "org.maxos.Calculator", self.shell())
        self.user("maxos-shell do settings:mouse")
        self.sees("Pointer speed", 15)
        self.scroll(10, 800, 500)
        self.press("Swipe with three or four fingers")
        self.picture("the switch for swipes")
        self.until("The window manager's settings", lambda: "<swipe>no</swipe>" in self.user("cat ~/.config/maxos/wm/rc.xml"), 8, 0.2)
        wait(1)
        self.check("Settings can leave the swipes to the programs", self.own("touchpad.gestures") is False and swipe(3, "right") == "org.maxos.Settings", self.shell())

    # --- a tablet ---
    def sign_in(self):
        if self.name != "tablet":
            return super().sign_in()
        self.picture("sign-in screen of a tablet")
        self.pad(PASSWORD, lambda place: self.finger(place))
        self.picture("the password is typed")
        self.finger((self.vm.display[0] / 2 + 137, self.find("Alex Kim")[1] + 50))  # the arrow in the field
        self.until("The desktop", lambda: self.sh("test -e /run/user/1000/maxos-ready && echo yes") == "yes", 40)
        self.check("Somebody can sign in with a finger on the keyboard of the sign-in screen", True)

    def tablet(self):
        wait(2)
        self.picture("desktop of a tablet")
        self.finger((496, 766))
        self.until("The Start menu", lambda: self.shell()["open"] == "start", 8, 0.3)
        self.finger((496, 766))
        self.until("The closed Start menu", lambda: self.shell()["open"] == "", 8, 0.3)
        self.check("A finger opens and closes the Start menu", True)

        self.finger((900, 300), seconds=0.8)  # resting there
        self.sees("Change the look", 8)
        self.picture("a finger rests on the desktop")
        self.check("A resting finger opens the menu of the desktop", True)
        self.finger((900, 560))
        wait(0.5)

        self.user("mkdir -p ~/many; cd ~/many; for i in $(seq -w 1 200); do echo $i > note$i.txt; done; maxos-shell do openfile:/home/alex/many")
        self.sees("note001.txt", 20)
        wait(1)
        self.picture("many files")
        self.finger((760, 560), (760, 230), seconds=0.03)
        wait(3)  # it glides on for a while
        self.picture("after a swipe")
        files = [(x + w // 2, y - 34) for line in self.words() for word, x, y, w, h in line if re.fullmatch(r"note(?!00)\d{3}\.txt", word) and 260 < y < 460]
        self.check("Swiping scrolls the files", files and "note001" not in self.last, self.last)
        self.finger(files[0], seconds=0.8)
        self.sees("Rename", 8)
        self.picture("a finger rests on a file")
        self.check("A resting finger opens the menu of a file", True)

        x, y = self.find("Open With")
        self.finger((x, y - 32))  # "Open"
        self.until("The text editor", lambda: self.front() == "org.maxos.TextEditor", 20, 0.3)
        self.finger((700, 300))
        self.until("The keyboard", lambda: self.sh("pgrep -x wvkbd-mobintl") != "", 8, 0.3)
        self.check("A tap into a text opens the keyboard", True)
        self.finger((1085, 766))  # its button beside the network, only there with a touch screen or without a keyboard
        self.until("The keyboard is gone", lambda: self.sh("pgrep -x wvkbd-mobintl") == "", 8, 0.3)
        self.finger((1085, 766))
        self.until("The keyboard", lambda: self.sh("pgrep -x wvkbd-mobintl") != "", 8, 0.3)
        wait(1)
        for key in ((768, 616), (960, 566), (192, 465), (256, 616)):  # h, i, Ctrl, s
            self.finger(key)
        self.picture("written with a finger")
        self.until("The saved file", lambda: self.sh("cat /home/alex/many/*.txt | grep -c ^hi") == "1", 10, 0.5)
        self.check("The button in the taskbar opens a keyboard, and it writes and saves", True)
        self.finger((1085, 766))
        self.until("The keyboard is gone", lambda: self.sh("pgrep -x wvkbd-mobintl") == "", 8, 0.3)

    # --- a laptop ---
    def power(self):
        self.give("battery.py", "pretend.py")
        level = "cat /sys/class/power_supply/BAT0/capacity; upower -i /org/freedesktop/UPower/devices/battery_BAT0 | sed -n 's/ *\\(state\\|percentage\\): *//p'"
        self.sh("python3 /root/battery.py 80 unplugged")
        self.until("The battery without the cable", lambda: self.sh(level).split() == ["80", "discharging", "80%"], 20)
        self.check("The battery is known, and that the cable is out", True)
        self.user("maxos-shell quick")
        self.check("Quick settings show it", self.find("80%"), self.last)
        self.picture("quick settings with a battery")
        self.vm.key("esc")

        self.sh("python3 /root/battery.py 15 unplugged")
        self.until("The notice about the battery", lambda: any("attery" in note for note in self.shell().get("notes", [])), 40)
        self.check("A notice comes when the battery is low", True)
        self.picture("battery is low")
        self.sh("python3 /root/battery.py 16 charging")
        self.until("The cable", lambda: "charging" in self.sh(level).split(), 20)
        self.check("It notices that the cable is back", True)

        self.vm.cmd("system_powerdown")  # before sleeping: QEMU loses the button there
        self.until("The power button", lambda: self.shell().get("open") == "power", 15)
        wait(0.6)
        self.picture("power button")
        self.check("The power button asks what to do", self.find("Restart"), self.last)
        self.vm.key("esc")

        self.sh("sync")
        self.background("python3 /root/pretend.py lid")
        self.until("The lid", lambda: self.sh("test -p /run/lid && busctl get-property org.freedesktop.UPower /org/freedesktop/UPower org.freedesktop.UPower LidIsPresent") == "b true", 15)
        wait(1)
        self.sh("while [ $(date +%-S) -lt 48 ]; do sleep 0.5; done", timeout=60)  # so that a minute passes in its sleep
        before = self.sh("date '+%-I:%M %p'")
        self.sh("echo close > /run/lid")
        self.until("Sleeping", lambda: self.vm.cmd("query-status")["status"] == "suspended", 25)
        self.check("Closing the lid puts the computer to sleep", True)
        time.sleep(14)
        self.vm.cmd("system_wakeup")
        began = time.time()
        self.vm.wait_agent(30)
        self.sh("echo open > /run/lid")
        self.numbers["awake after (s)"] = round(time.time() - began, 1)
        self.until("The locked screen", lambda: self.sh("pgrep -u alex -f '^/usr/bin/maxos-lock|^maxos-lock'"), 15)
        wait(1.5)
        self.picture("locked after sleeping")
        self.check("It is locked after waking up", True)
        self.type(PASSWORD)
        self.until("The desktop after waking up", lambda: not self.sh("pgrep -u alex -f '^/usr/bin/maxos-lock|^maxos-lock'"), 15)
        wait(1)
        now = self.sh("date '+%-I:%M %p'")
        self.check("The clock in the taskbar has not stood still", now != before and self.find(now), (before, now, self.last))
        failed = self.sh("systemctl --failed --no-legend --plain; systemctl --user -M alex@ --failed --no-legend --plain")
        self.check("The desktop is back and no service failed", not failed, failed)
        self.check("The network is back", "connected" in self.sh("for i in $(seq 20); do nmcli -t -f STATE general | grep -x connected && break; sleep 0.5; done"))

    def empty(self):
        self.give("battery.py")
        self.sh("python3 /root/battery.py 7 unplugged")
        self.until("The notice about the battery", lambda: any("attery" in note for note in self.shell().get("notes", [])), 40)
        self.picture("battery is nearly empty")
        self.sh("python3 /root/battery.py 2 unplugged; sync")
        began = time.time()
        off = self.vm.wait_off(90)
        self.check("It turns off by itself before the battery is empty", off)
        self.numbers["off after 2 % (s)"] = round(time.time() - began)
        if off:
            self.start()
            self.up()
            # The log on the disk is closed before the last step, so that one isn't in it
            told = self.sh("journalctl -b -1 -o cat -g 'System is powering down|Stopped NetworkManager.service|Stopped udisks2|Stopped polkit' | sort -u")
            self.check("That was a shutdown in good order", "powering down" in told and "Stopped" in told, told or self.sh("journalctl -b -1 -o cat | tail -n 5"))

    # --- things without a cable ---
    def wireless(self):
        self.give("cafe.sh")
        self.sh("bash /root/cafe.sh", timeout=60)
        self.user("maxos-shell quick wifi")
        self.press("Cafe", 40)
        self.picture("Wi-Fi of the café")
        self.type("wrong-coffee")
        self.sees("not right", 25)
        self.picture("wrong password")
        self.check("A wrong Wi-Fi password is noticed at once and asked again", True)
        self.type("coffee123")
        name = "nmcli -t -g GENERAL.CONNECTION device show wlan0"
        self.until("The connection", lambda: self.sh(name) == "Cafe", 40)
        self.picture("connected")
        self.check("Wi-Fi with WPA3 works", self.sh("ping -c 1 -W 3 10.77.0.1 > /dev/null && echo yes") == "yes")
        self.check("A wrong password leaves nothing behind", self.sh("nmcli -t -f NAME connection show | grep -c Cafe") == "1", self.sh("nmcli connection show"))
        self.vm.key("esc")

        # The printer in that network is found without anybody asking for it
        self.until("The printer", lambda: "Cafe" in self.sh("lpstat -e"), 60, 1)
        self.check("The printer in the network appears by itself", True)
        self.user("printf 'Hello from MaxOS\\n' | lp -d $(lpstat -e | grep -m1 Cafe)")
        self.until("The printed page", lambda: self.sh("find /run/cafe/spool -type f -size +0 | head -n 1"), 60, 1)
        self.check("It prints", True)

        self.user("maxos-shell do settings:network")
        self.press("Connect…", 15)
        wait(0.5)
        self.picture("hidden network")
        self.type("Attic", enter=False)
        self.vm.key("tab")
        self.type("dusty boxes")
        self.until("The hidden network", lambda: self.sh(name) == "Attic", 45)
        self.check("A hidden network with the older WPA2 works", self.sh("ping -c 1 -W 3 10.78.0.1 > /dev/null && echo yes") == "yes")
        self.picture("network settings")

    def bluetooth(self):
        self.give(BTVIRT)
        # Two Bluetooth adapters that hear each other: MaxOS takes one, and the other one plays a phone
        self.user("maxos-shell quick")
        wait(1)
        self.check("Without an adapter Bluetooth isn't available", self.find("Not available"), self.last)
        self.background("/root/btvirt -l2")
        self.until("Bluetooth", lambda: self.find("Bluetooth") and not self.find("Not available"), 20)
        self.check("An adapter that is plugged in is there at once", True)
        self.vm.key("esc")
        self.user("maxos-shell quick bluetooth")
        look = "for a in $(bluetoothctl list | cut -d' ' -f2); do bluetoothctl show $a | grep -q 'Discovering: %s' && echo $a; done"
        self.until("The search", lambda: self.sh(look % "yes") and self.sh(look % "no"), 20)
        phone = self.sh(look % "no")
        self.background(f"bash -c '(echo select {phone}; sleep 0.5; echo power on; echo system-alias Telephone; echo pairable on; echo discoverable on; echo default-agent; for i in $(seq 90); do sleep 1; echo yes; done) | bluetoothctl'")
        self.press("Telephone", 40)
        self.sees("show this code", 20)
        self.picture("the same code on both")
        self.press("connect", 10)
        self.until("The connection by Bluetooth", lambda: self.sh("bluetoothctl devices Paired"), 40)
        wait(1)
        self.picture("Bluetooth")
        self.check("A Bluetooth device is found and paired", True)

    # --- things with a cable ---
    def stick(self, image, name):
        """Plugs in a USB drive"""
        self.vm.cmd("blockdev-add", **{"node-name": name + "-file", "driver": "raw", "file": {"driver": "file", "filename": image}})
        self.vm.cmd("device_add", driver="usb-storage", id=name, drive=name + "-file", removable=True, bus="xhci.0")

    def plugged(self):
        vm = self.vm
        self.give("pretend.py", "devices.html", "share.html")
        # A phone and a headset are plugged in from the start, see SCENARIOS
        self.until("The phone", lambda: "mtp://" in self.user("gio mount -li"), 20)
        self.check("The phone shows up", True)
        self.check("The headset is known and used", "AUDIO" in self.user("wpctl status | grep '\\*'").upper(), self.user("wpctl status | head -n 40"))
        with open(f"{WORK}/{self.name}/stick.img", "wb") as f:
            f.truncate(64 << 20)
        subprocess.run(["mkfs.exfat", "-L", "HOLIDAY", f.name], check=True, stdout=subprocess.DEVNULL)
        self.stick(f.name, "holiday")
        self.user("maxos-shell do open:org.maxos.Files")
        self.press("HOLIDAY", 25)
        self.until("The USB drive", lambda: self.sh("findmnt -no TARGET -S LABEL=HOLIDAY"), 15)
        self.picture("USB drive in Files")
        place = self.sh("findmnt -no TARGET -S LABEL=HOLIDAY")
        self.check("A USB drive with exFAT opens with one click", self.user(f"echo hello > '{place}/letter.txt'; cat '{place}/letter.txt'") == "hello", place)

        # Drives that Windows encrypted: one with its password, one with its recovery key
        folder = bitlocker()
        for name, image, key in (("to-go", "bitlk-togo-aes-xts-128", "anaconda"), ("inside", "bitlk-aes-xts-128", "235818-357951-253979-013365-241120-245575-342914-591910")):
            shutil.copy(f"{folder}/{image}.img", f"{WORK}/{self.name}/{name}.img")
            before = set(self.sh("lsblk -rno NAME,FSTYPE | grep -c BitLocker || true").split())
            self.stick(f"{WORK}/{self.name}/{name}.img", name)
            self.until("The encrypted drive", lambda before=before: set(self.sh("lsblk -rno NAME,FSTYPE | grep -c BitLocker || true").split()) != before, 15)
            # The makers of these drives emptied them, so they get files of their own first
            told = self.sh(f"""d=$(lsblk -rno PATH,FSTYPE | awk '$2 == "BitLocker" {{ print $1 }}' | tail -n 1); printf %s '{key}' | cryptsetup open --type bitlk "$d" fill -d - &&
                echo 'Dear Kim, {name}' > /root/letter.txt && mkfs.ntfs -Q -F -q -L {name.upper()} /dev/mapper/fill > /dev/null 2>&1 && ntfscp -q /dev/mapper/fill /root/letter.txt letter.txt; echo $?; cryptsetup close fill""")
            self.check(f"The drive {name} is prepared", told.endswith("0"), told)
            self.press("DESKTOP-NPM7", 25, nth=-1)  # Windows names such a drive after the computer
            self.sees("Password", 15)
            wait(0.5)
            vm.type(key)
            vm.key("ret")
            self.until("The opened drive", lambda name=name: self.user(f"cat /media/alex/{name.upper()}/letter.txt") == f"Dear Kim, {name}", 25)
            self.picture(f"BitLocker drive {name}")
            self.check(f"A BitLocker drive opens with its {'password' if key == 'anaconda' else 'recovery key'}, also for writing",
                       self.user(f"cd /media/alex/{name.upper()} && echo answer > answer.txt && sync && cat answer.txt") == "answer", self.sh("mount | grep media"))

        # What a web page gets: camera, microphone, controller, touch screen
        self.sh("modprobe vivid n_devs=1 node_types=0x1; modprobe uinput")
        self.background("python3 /root/pretend.py pad 90")
        self.browser("devices.html")
        self.sees("Allow", 60)
        self.picture("may Firefox use the camera")
        self.press("Allow", 10, nth=-1)
        self.sees("camera vivid", 25)
        wait(0.5)
        self.picture("devices in the browser")
        self.check("The camera works in the browser", "camera" in self.last and "vivid" in self.last, self.last)
        self.check("The microphone works in the browser", "microphone" in self.last and "microphone: waiting" not in self.last, self.last)
        self.until("The controller", lambda: self.find("pressed"), 15, 0.5)
        self.check("The controller works in the browser", True)
        self.finger((900, 420))
        self.until("The touch screen", lambda: self.find("touch") and re.search(r"touch: 9\d\d", self.last), 10, 0.5)
        self.check("The touch screen works", True)

        # Sharing the screen in a video call
        self.browser("share.html")
        self.press("Share my screen", 25)
        self.sees("see your screen", 20)
        wait(1)
        vm.key("alt-a")
        self.sees("want to share", 20)
        wait(0.5)
        self.picture("what to share")
        self.press("Everything", 10)
        vm.key("ret")
        self.until("The shared screen", lambda: self.find("shared") and "1280x800" in self.last.replace(" ", ""), 25, 0.5)
        wait(1)
        self.picture("sharing")
        self.check("The screen can be shared", True)

    # --- a second computer ---
    def shared(self):
        self.give("other_pc.py")
        self.sh("python3 /root/other_pc.py plug")

        def look(password=PASSWORD):
            return json.loads(self.sh(f"python3 /root/other_pc.py look '{password}'", timeout=60))
        self.user("mkdir -p ~/Documents ~/Pictures/Trips; echo 'Dear Kim' > ~/Documents/letter.txt")
        wait(1)
        first = look()
        self.check("At first, nothing of this computer can be reached", not first["ports"] and not first["name"], first)

        self.user("maxos-shell do 'command:maxos-settings sharing /home/alex/Documents'")
        self.sees("Share “Documents”", 20)
        self.press("Documents", 5, nth=1, times=3)  # the field below the title: another name
        self.vm.type("Papers")
        self.press("Your password", nth=-1)  # the page behind it has these words as well
        self.vm.type("wrong")
        self.vm.key("ret")
        self.sees("The password is not right", 20)
        self.check("Only with the right password", not look()["ports"])
        self.press("Others can also change and delete files")  # a click on the text counts as well
        self.press("Your password", nth=-1)  # the page behind it has these words as well
        self.vm.type(PASSWORD)
        self.picture("share a folder")
        self.vm.key("ret")
        self.sees("others can change files", 90)
        self.picture("shared")
        self.user(f"echo {PASSWORD} | systemd-run --user --pipe --wait -q maxos-sharing add ~/Pictures/Trips", timeout=60)
        wait(1)
        seen = look()
        self.check("The other computer finds this one like Windows does", seen["name"] == "MAXOS-PC", seen)
        self.check("It sees both folders and nothing else", sorted(seen.get("folders", [])) == ["Papers", "Trips"] and seen["ports"] == [445], seen)
        self.check("It reads and writes in one of them", seen["letter"] == "Dear Kim" and self.user("stat -c %U ~/Documents/from-other.txt") == "alex", seen)
        self.check("It can only read in the other", seen["read only"], seen)
        self.check("Not without the right password", seen["wrong password"] and seen["nobody"], seen)
        self.check("Encrypted connections work", seen["encrypted"], seen)

        self.user("systemd-run --user --pipe --wait -q maxos-sharing folders off")
        off = look()
        self.check("Switched off, nothing can be reached", not off["ports"] and not off["name"], off)

        # Somebody signs in from the other computer. The switch asks for the password first
        x, y = self.find("Remote terminal (SSH)")
        self.vm.click(1144, y + 9)
        self.sees("Do you want to allow this", 15)
        wait(0.6)
        self.vm.type(PASSWORD)
        self.vm.key("ret")
        self.sees("ssh alex@10.0.2.15", 90)
        self.picture("remote terminal")
        seen = look()
        self.check("Signing in from the other computer works, but not as root", seen["ports"] == [22] and seen["ssh"] == ["alex"] and seen["root"], seen)
        self.sh("maxos-sharing terminal off")
        self.check("And it can be switched off", not look()["ports"])


if __name__ == "__main__":
    main(Devices, __doc__, "test-devices")
