#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Uses the App Store, files from the web and Remote Desktop on an installed MaxOS, with pointer and keyboard.

    apps.py DISK [SCENARIO...] [--out DIR] [--jobs N]

DISK is an installed MaxOS (tests/idle.py and tests/run.py --keep leave one). It isn't changed. The scenarios
"store" and "files" load real apps from the internet. For "remote" this computer pretends to be the other one.
Needs /dev/kvm, tesseract, Xvfb, xterm, freerdp-shadow-cli3 and winpr-hash3.
"""
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from person import WORK, Person, main  # noqa: E402
from vm import wait  # noqa: E402

FLATHUB = "https://dl.flathub.org/repo/appstream/"
DEBIAN = "https://deb.debian.org/debian/pool/main/g/galculator/"
WINDOWS = "/var/cache/maxos/winapps"  # tests/windows.py fetches these
APPIMAGE = "https://github.com/keepassxreboot/keepassxc/releases/download/2.7.10/KeePassXC-2.7.10-x86_64.AppImage"


class Apps(Person):
    """Somebody who gets apps and works on another computer"""
    SCENARIOS = {
        "store": {"about": "Apps from Flathub, Debian and for Windows from the App Store, without a network, removing"},
        "files": {"about": "A .deb, a .flatpakref and an AppImage from the web, by double-click"},
        "windows": {"about": "Windows programs are removed through the Start menu and the App Store"},
        "remote": {"about": "The screen of another computer: passwords, names, certificates, saved computers"},
    }

    def machine(self):
        return {"memory": 4096, "cpus": 4}

    # --- the App Store ---
    def get(self, word, name, timeout=400):
        """Looks for an app and installs it from its page"""
        self.vm.key("ctrl-f")
        wait(0.3)
        self.vm.key("ctrl-a")
        self.vm.type(word)
        self.vm.key("ret")
        self.sees("Results for", 20)
        spot = []

        def there():  # among the results, not in the search field
            found = [place for place in (self.find(name, n) for n in range(5)) if place and place[0] > 280 and 100 < place[1] < 330]
            row = min((place[1] for place in found), default=0) + 40  # a longer name takes two lines and begins higher
            spot[:] = sorted(place for place in found if place[1] < row)
            return spot  # the best match is in the first two rows
        self.until(f"{name} among the results", there, 40, 0.4)
        wait(0.4)
        self.vm.click(*spot[0])
        self.sees("Back", 15)
        self.until("The button to install it", lambda: self.find("Install"), 60, 0.5)

    def work(self, name, timeout):
        """Presses Install and waits until the app can be opened"""
        began = time.time()
        self.press("Install")
        self.until(f"Installing {name}", lambda: (self.find("Open") or (0, 999))[1] < 380, timeout, 1.5)  # the button, not a word in a picture
        self.numbers[f"{name} from the store (s)"] = round(time.time() - began)

    def store(self):
        self.user("maxos-shell do open:org.maxos.Store")
        self.sees("Discover", 20)
        self.sees("Popular", 40)
        self.picture("discover")

        self.get("clocks", "Clocks")
        self.sees("Choose where it comes from", 60)  # it is in Debian as well, and much smaller there
        self.picture("an app")
        self.work("Clocks", 500)
        self.picture("installed")
        self.press("Open")
        self.until("The window of Clocks", lambda: self.opened("org.gnome.clocks"), 40)
        wait(3)
        self.picture("clocks runs")
        self.check("An app installs in the App Store without a password and starts", True)
        self.vm.key("alt-f4")
        self.until("The closed window", lambda: not self.opened("org.gnome.clocks"), 15)

        x, y = self.find("Open")
        self.vm.click(x + 118, y)  # “Remove”, beside it: too pale for the reader
        self.sees("Files you made with it stay", 15)
        self.picture("remove")
        wait(0.6)
        self.vm.key("tab")
        self.vm.key("ret")
        self.sees("Do you want to allow this", 20)  # it is gone for everybody then
        wait(0.6)
        self.vm.type("secret12\n")
        self.until("Removing it", lambda: self.sh("dpkg-query -W -f '${Status}' gnome-clocks 2>/dev/null | grep -c '^install ok'") == "0", 90, 1)
        self.check("It can be removed again, with the password", True)
        wait(1)

        self.press("Back")
        self.get("7-zip", "7-Zip")
        self.picture("a Windows program")
        self.work("7-Zip", 240)
        self.press("Open")
        self.until("The window of 7-Zip", lambda: self.opened("7-zip", "7zfm"), 60)
        wait(2)
        self.picture("7-Zip runs")
        self.check("A Windows program installs in the App Store and starts", True)
        self.vm.key("alt-f4")
        self.until("The closed window", lambda: not self.opened("7zfm"), 15)

        self.press("Installed", nth=-1)  # not the word in the text about the app
        self.sees("Installed apps", 15)
        self.check("It is in the list of installed apps", self.find("7-Zip"), self.last)
        self.picture("installed apps")
        self.press("Updates", nth=-1)
        self.until("The answer about updates", lambda: self.find("Everything is up to date") or self.find("Update all"), 90, 1)
        self.picture("updates")

        # Without a network, and when it is back
        self.sh("nmcli networking off")
        self.press("Learning")
        self.until("A word about the missing network", lambda: self.find("Try again"), 60, 1)
        self.picture("without a network")
        self.check("Without a network the store says so", self.find("reached") or self.find("network") or self.find("internet"), self.last)
        self.sh("nmcli networking on; nm-online -q -t 20")
        self.until("The apps", lambda: not self.find("reached"), 40, 1)
        wait(2)
        self.check("And goes on by itself when it is back", not self.find("reached"), self.last)
        self.vm.key("alt-f4")
        self.check("Nothing keeps running after the window is closed", self.gone("maxos-store"), self.sh("pgrep -af maxos-store"))

    def gone(self, program, seconds=8):
        for _ in range(seconds * 2):
            if self.sh(f"pgrep -x {program[:15]} || true") == "":
                return True
            time.sleep(0.5)
        return False

    # --- removing a Windows program in the two ways people know ---
    def windows(self):
        names = lambda: [a["name"] for a in json.loads(self.user("maxos-wine apps --json") or "[]")]  # noqa: E731
        self.user("mkdir -p ~/Downloads")
        for file, program in (("PuTTY.PuTTY.msi", "PuTTY"), ("7zip.7zip.msi", "7-Zip")):
            self.vm.push(f"{WINDOWS}/{file}", f"/home/alex/Downloads/{file}")
            self.user(f"maxos-wine install --silent ~/Downloads/{file} > ~/install.log 2>&1 < /dev/null", timeout=240)
            self.check(f"{program} is installed", any(program in n for n in names()), names())

        self.user("maxos-shell do start")
        wait(1)
        self.vm.type("putty")
        self.sees("PuTTY", 15)
        wait(0.6)
        self.vm.click(*self.find("PuTTY"), button="right")
        self.press("Uninstall")
        self.sees("Files you made with it stay", 20)
        self.picture("start menu asks")
        wait(0.6)
        self.vm.key("tab")
        self.vm.key("ret")
        self.until("Removing PuTTY", lambda: not any("PuTTY" in n for n in names()), 90, 1)
        self.until("Its entries are gone from the menu", lambda: not self.user("ls ~/.local/share/applications | grep -i putty || true"), 20, 1)
        self.check("The Start menu removes a Windows program", True)
        wait(1)
        self.picture("putty is gone")
        self.vm.key("alt-f4")

        self.user("maxos-shell do open:org.maxos.Store")
        self.sees("Discover", 20)
        self.press("Installed")
        self.sees("Installed apps", 15)
        wait(1)
        self.picture("the store's list")
        self.vm.click(1172, self.find("7-Zip")[1] + 9)  # the bin in the same row
        self.sees("Its own uninstaller", 15)
        self.picture("the store asks")
        wait(0.6)
        self.vm.key("tab")
        self.vm.key("ret")
        self.until("Removing 7-Zip", lambda: not names(), 90, 1)
        self.until("Its entries are gone from the menu", lambda: not self.user("grep -l X-MaxOS-Windows ~/.local/share/applications/*.desktop 2>/dev/null || true"), 20, 1)
        self.check("The App Store removes a Windows program", True)
        self.vm.key("alt-f4")

    # --- files from the web ---
    def files(self):
        listing = subprocess.run(["curl", "-sSfL", DEBIAN], check=True, capture_output=True, text=True).stdout
        package = max(part.split('"')[0] for part in listing.split('href="') if part.startswith("galculator_") and part.split('"')[0].endswith("_amd64.deb"))
        self.user(f"mkdir -p ~/Downloads; cd ~/Downloads; curl -sSfLO {DEBIAN}{package}; curl -sSfLO {FLATHUB}org.gnome.Mines.flatpakref; curl -sSfLO {APPIMAGE}; ls", timeout=240)
        self.user("maxos-shell do openfile:/home/alex/Downloads")
        self.sees("Downloads", 20)
        wait(1)
        self.picture("downloads")

        self.vm.click(397, 150, count=2)  # its name takes two lines, which the picture reader can't put together
        self.sees("Install this file", 30)
        self.picture("a deb file")
        self.check("A .deb file opens in the App Store, with a warning", self.find("nobody has checked it"), self.last)
        self.press("Install this file")
        self.sees("Do you want to allow this", 20)
        wait(0.6)
        self.vm.type("secret12")
        self.vm.key("ret")
        self.until("Installing the file", lambda: self.find("Open"), 120, 1)
        self.check("It installs after the password", self.sh("dpkg-query -W -f '${Status}' galculator") == "install ok installed")
        self.vm.key("alt-f4")
        wait(1)
        self.vm.key("alt-f4")
        wait(1)

        self.user("maxos-shell do openfile:/home/alex/Downloads/org.gnome.Mines.flatpakref")
        self.sees("Mines", 60)
        self.until("The button", lambda: self.find("Install"), 60, 0.5)
        self.picture("a flatpakref file")
        self.press("Install")
        self.until("Installing it", lambda: self.find("Open"), 500, 1.5)
        self.press("Open")
        self.until("The window of Mines", lambda: self.opened("org.gnome.Mines"), 40)
        self.check("A .flatpakref file installs its app", True)
        wait(2)
        self.picture("mines")
        self.vm.key("alt-f4")
        wait(1)
        self.vm.key("alt-f4")
        wait(1)

        file = "~/Downloads/" + os.path.basename(APPIMAGE)
        self.user(f"maxos-shell do openfile:$(echo {file})")
        self.until("The window of the AppImage", lambda: self.opened("keepassxc"), 40)
        wait(2.5)
        self.picture("an AppImage")
        self.check("An AppImage starts when it is opened", True)
        self.vm.key("esc")  # its own question about updates
        wait(1)
        self.vm.key("alt-f4")
        self.until("The closed window", lambda: not self.opened("keepassxc"), 15)
        self.user(f"app install --yes --quiet {file}", timeout=60)
        self.check("“app install” puts it into the Start menu", "KeePassXC" in self.user("app list; cat ~/.local/share/applications/appimage-*.desktop | grep ^Name="), self.user("app list"))
        self.user("app remove --yes --quiet KeePassXC", timeout=60)
        self.check("“app remove” takes it out again", "KeePassXC" not in self.user("app list; ls ~/.local/share/applications"), self.user("app list"))

    # --- another computer ---
    def server(self, number, password="coffee123"):
        """A computer that can be used with Remote Desktop: a screen nobody sees, with something to recognize on it"""
        folder = f"{WORK}/{self.name}/other"
        os.makedirs(folder, exist_ok=True)
        hashed = subprocess.run(["winpr-hash3", "-u", "kim", "-p", password, "-f", "sam"], check=True, capture_output=True, text=True).stdout
        with open(folder + "/sam", "w", encoding="utf-8") as f:
            f.write(hashed.strip() + "\n")
        shutil.rmtree(folder + "/config", ignore_errors=True)  # with a new certificate
        screen, everyone = f":{number}", {**os.environ, "HOME": folder, "XDG_CONFIG_HOME": folder + "/config"}
        parts = [subprocess.Popen(["Xvfb", screen, "-screen", "0", "1024x700x24", "-nolisten", "tcp"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)]
        time.sleep(1.5)
        everyone["DISPLAY"] = screen
        parts.append(subprocess.Popen(["xterm", "-fa", "Monospace", "-fs", "26", "-geometry", "44x12+20+20", "-e", "sh -c 'printf \"\\n    KIM WAS HERE\\n\"; exec cat'"], env=everyone, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        # -gfx: version 3.34 of this server numbers its pictures wrongly there and stops after eight of them
        with open(folder + "/log", "ab") as log:
            parts.append(subprocess.Popen(["freerdp-shadow-cli3", f"/port:{self.port}", "/sec:nla", f"/sam-file:{folder}/sam",
                                           "-gfx"], env=everyone, stdout=log, stderr=log))
        self.parts = parts
        time.sleep(1.5)

    def no_server(self):
        for part in reversed(getattr(self, "parts", [])):
            part.kill()
            part.wait()
        self.parts = []

    def remote(self):
        self.port = 13390
        address = f"10.0.2.2:{self.port}"
        try:
            self.server(97)
            self.user("maxos-shell do open:org.maxos.RemoteDesktop")
            self.sees("Use another computer from here", 20)
            self.picture("remote desktop")
            self.vm.type("no-such-computer")
            self.vm.key("ret")
            self.sees("Sign in with an account", 15)
            wait(0.5)
            self.vm.type("kim\tx\n")
            self.sees("There is no computer with the name", 40)
            self.picture("unknown name")
            self.check("A name that doesn't exist is said in plain words", True)
            self.check("And it isn't kept in the list", not self.own("remote.computers"), self.own("remote.computers"))

            self.press("no-such-computer", nth=0, times=3)
            self.vm.key("ctrl-a")
            self.vm.type(address + "\n")
            self.sees("Sign in with an account", 15)
            wait(0.5)
            self.vm.type("kim\twrong\n")
            self.sees("The name or the password is not right", 40)
            self.picture("wrong password")
            self.check("A wrong password is asked for again", True)
            wait(0.5)
            self.vm.type("coffee123\n")
            self.sees("KIM WAS", 40)
            wait(1)
            self.picture("the other computer")
            self.check("Its screen appears in a window", True)
            self.press("KIM WAS")  # no window manager over there: what is under the pointer gets the keyboard
            self.vm.type("    hello from maxos\n")  # not at the edge, where the picture reader misses letters
            self.sees("hello from maxos", 20)
            self.check("Typing there works", True)
            self.vm.key("alt-f4")
            wait(2)

            self.user("maxos-shell do open:org.maxos.RemoteDesktop")
            self.sees("Your computers", 20)
            self.picture("saved computers")
            self.press("Connect", nth=-1)
            self.sees("KIM WAS", 40)
            self.check("A saved computer opens without asking again", True)

            self.no_server()
            self.sees("broke off", 40)
            self.picture("broke off")
            self.check("When the connection breaks, that is said in plain words", True)
            self.press("Connect", nth=-1)
            self.sees("does not answer", 60)
            self.picture("switched off")
            self.check("A computer that is off is said in plain words", True)

            self.server(98)
            self.press("Connect", nth=-1)
            self.sees("Connect anyway", 40)
            self.picture("another certificate")
            self.check("Another certificate than last time needs a decision", True)
            wait(0.6)
            self.press("Connect anyway")
            self.sees("KIM WAS", 40)
            self.check("And after it the connection works", True)
            self.vm.key("alt-f4")
            wait(2)
            self.user("maxos-shell do open:org.maxos.RemoteDesktop")
            self.sees("Your computers", 20)
            self.press("Connect", nth=-1)
            self.sees("KIM WAS", 40)
            self.check("The new certificate is known from then on", True)
        finally:
            self.no_server()


if __name__ == "__main__":
    main(Apps, __doc__, "test-apps")
