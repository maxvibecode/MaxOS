#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests how MaxOS updates itself, with real packages in real virtual machines.

    update.py DISK [SCENARIO...] [--jobs N] [--disks FOLDER]

DISK is an installed MaxOS, or an ISO that is installed first. FOLDER has the disks that
"tests/run.py ISO encrypted by-hand --keep" leaves behind, for the scenarios that need them.
Every scenario has its own copy of the disk and its own imitation of the releases on GitHub
(fake_github.py), filled by the real tools/publish.py and signed with a key made for the tests.
Debian's packages come from Debian's servers, as on any computer.

These only run when they are asked for, two of them by the workflows of the pipeline:
    kernel-real
             the kernel of some weeks ago is replaced by today's (from snapshot.debian.org)
    driver   a computer with a card from NVIDIA; loads about 400 MB
    apps     older apps are renewed; loads about 400 MB from Flathub, GitHub and 7-zip.org
    firmware a test device gets new firmware
    last     DISK is the last published ISO; it gets the packages in /var/tmp/maxos-build/repo
    watch    DISK is the last published ISO; it asks the real servers. When what they offer does not
             work and the part to blame is known, OUT/watch/hold.json says which (pipeline.py hold)"""
import argparse
import concurrent.futures
import contextlib
import glob
import hashlib
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import time
import traceback
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import idle  # noqa: E402
from run import PASSWORD, Failed, Scenario  # noqa: E402
from vm import VM, VMError, overlay, wait  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.dirname(HERE)
with open(SOURCE + "/release/distribution.conf", encoding="utf-8") as about:
    CODENAME = re.search(r"(?m)^Debian=(\S+)", about.read())[1]
WORK = "/var/tmp/maxos-build/update"
REPO = "/var/tmp/maxos-build/repo"
CLEAN = {**os.environ, "PATH": "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin", "LC_ALL": "C.UTF-8"}
FIRST, SECOND, THIRD, FOURTH = "29990101.1", "29990108.1", "29990115.1", "29990601.1"  # newer than every real build


def do(*words, **options):
    result = subprocess.run(words, capture_output=True, text=True, check=False, env=options.pop("env", CLEAN), **options)
    if result.returncode:
        raise Failed(f"{' '.join(words)[:200]}: {(result.stderr or result.stdout)[-600:]}")
    return result.stdout


def test_key():
    """A key that only signs what these tests publish"""
    folder = f"{WORK}/key"
    if not os.path.exists(folder + "/maxos.gpg"):
        os.makedirs(folder, mode=0o700, exist_ok=True)
        env = {**CLEAN, "GNUPGHOME": folder}
        do("gpg", "--batch", "--quiet", "--passphrase", "", "--quick-generate-key", "MaxOS tests <tests@maxos.invalid>", "ed25519", "sign", "never", env=env)
        with open(folder + "/secret.asc", "w", encoding="ascii") as f:
            f.write(do("gpg", "--armor", "--export-secret-keys", env=env))
        with open(folder + "/maxos.gpg", "wb") as f:
            f.write(subprocess.run(["gpg", "--export"], capture_output=True, check=True, env=env).stdout)
    return folder


def free_port(first):
    """FIRST, or if a test that was broken off still uses it, one of the next hundreds"""
    for port in range(first, first + 1000, 100):
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind(("", port))
                return port
            except OSError:
                pass
    raise Failed(f"No port is free from {first} on")


class Hub:
    """The releases on GitHub as one scenario sees them"""

    def __init__(self, name, port):
        self.dir, self.port, self.system = f"{WORK}/{name}", port, "1.0.0"
        shutil.rmtree(self.dir, ignore_errors=True)
        os.makedirs(self.dir + "/release")
        os.makedirs(self.dir + "/hub")
        key = test_key()
        shutil.copy(key + "/maxos.gpg", self.dir + "/release/maxos.gpg")
        with open(key + "/secret.asc", encoding="ascii") as f:
            secret = f.read()
        with open(self.dir + "/release/distribution.conf", "w", encoding="ascii") as f:
            f.write(f"Address=http://10.0.2.2:{port}/maker/maxos/releases\n")
        here = f"http://127.0.0.1:{port}"
        self.env = {**CLEAN, "MAXOS_RELEASE": self.dir + "/release", "GITHUB_REPOSITORY": "maker/maxos", "GITHUB_API_URL": here, "GITHUB_SERVER_URL": here, "GITHUB_TOKEN": "x", "MAXOS_SIGNING_KEY": secret}
        self.process = subprocess.Popen([sys.executable, HERE + "/fake_github.py", self.dir + "/hub", str(port)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with contextlib.suppress(subprocess.TimeoutExpired):
            raise Failed(f"The imitation of GitHub can't start on port {port}: {self.process.wait(1)}")

    @property
    def major(self):
        return int(self.system.split(".")[0])

    def number(self, more):
        """A version after that of the computer"""
        a, b, c = (int(n) for n in self.system.split("."))
        return f"{a}.{b}.{c + more}"

    def full(self, build):
        """The version of a package in one of the test's releases"""
        return f"{self.system}+maxos{self.major}.{build}"

    def knob(self, name, value):
        path = f"{self.dir}/hub/{name}"
        if value is None:
            if os.path.exists(path):
                os.remove(path)
        else:
            with open(path, "w", encoding="ascii") as f:
                f.write(str(value))

    def log(self):
        try:
            with open(self.dir + "/hub/log", encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ""

    def package(self, name, build, change=None, control=(), version=None, base=None):
        """A package made from the built one, with another version and changed files"""
        folder, target = f"{self.dir}/make/{name}", f"{self.dir}/debs-{build}"
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(os.path.dirname(folder), exist_ok=True)
        os.makedirs(target, exist_ok=True)
        do("dpkg-deb", "-R", base or glob.glob(f"{REPO}/{name}_*.deb")[0], folder)
        version = version or self.full(build)
        if change:
            change(folder)
        with open(folder + "/DEBIAN/control", encoding="utf-8") as f:
            text = f.read()
        for key, value in {"Package": name, "Version": version, "MaxOS-Source": hashlib.sha256(f"{name} {version}".encode()).hexdigest()[:16], **dict(control)}.items():
            text = re.sub(rf"(?m)^{key}:.*\n", "", text)
            text = f"{key}: {value}\n{text}" if value else text
        with open(folder + "/DEBIAN/control", "w", encoding="utf-8") as f:
            f.write(text)
        path = f"{target}/{name}_{version}_test.deb"
        do("dpkg-deb", "--root-owner-group", "-Zzstd", "-z1", "-b", folder, path)
        shutil.rmtree(folder)
        return path

    def release(self, build, version="", news=None, hold=None, following=None, consists=None):
        """The package maxos-release of a build"""
        for name, value in (("news", news or {}), ("holds", hold or {}), ("next", following or {})):
            with open(f"{self.dir}/release/{name}.json", "w", encoding="utf-8") as f:
                json.dump(value, f)
        version = version or self.system
        out, major = f"{self.dir}/news", version.split(".")[0]
        do(sys.executable, SOURCE + "/packages/maxos-release/files/news.py", SOURCE, self.dir + "/release", version, build, CODENAME, out)
        with open(out + "/control", encoding="utf-8") as f:
            told = json.loads(f.read().removeprefix("MaxOS-News: "))
        if consists:
            told["packages"] = consists(told["packages"])
            with open(out + "/system-packages", "w", encoding="utf-8") as f:
                f.write("\n".join(told["packages"]) + "\n")

        def change(folder):
            for name, place in (("os-release", "lib"), ("release.json", "share/maxos"), ("repository.json", "share/maxos"), ("system-packages", "share/maxos")):
                shutil.copy(f"{out}/{name}", f"{folder}/usr/{place}/{name}")
            os.makedirs(folder + "/usr/share/keyrings", exist_ok=True)
            shutil.copy(self.dir + "/release/maxos.gpg", folder + "/usr/share/keyrings/maxos.gpg")
        return self.package("maxos-release", build, change, {"MaxOS-News": json.dumps(told, separators=(",", ":"))}, version=f"{version}+maxos{major}.{build}")

    def publish(self, build, channel="stable", version="", folder="", beside=False):
        return do(sys.executable, SOURCE + "/tools/publish.py", folder or f"{self.dir}/debs-{build}", "--channel", channel, "--build", build, *(["--version", version] if version else []), *(["--beside"] if beside else []), env=self.env).strip()

    def close(self):
        self.process.kill()
        self.process.wait()


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(path, mode)


class Update(Scenario):
    """One computer and what happens to it"""

    def __init__(self, name, args, port):  # noqa: super().__init__ is for installations
        self.name, self.args, self.out = name, args, os.path.join(args.out, name)
        self.options = SCENARIOS[name]
        self.checks, self.numbers, self.vm, self.last = [], {}, None, ""
        self.disk = f"{WORK}/{name}.qcow2"
        self.port = port
        self.ticking = False

    def start(self, **more):
        kept = self.args.disks.get(self.options.get("disk"), "").removesuffix(".qcow2") + "/uefi-vars.fd"  # beside another system, the firmware has to know which one to start
        self.vm = VM(f"update-{self.name}", nvram=kept if os.path.exists(kept) else None, disk=self.disk, firmware=self.options.get("firmware", "uefi"), memory=self.options.get("memory", 3072), cpus=self.options.get("cpus", 3), workdir=f"{WORK}/{self.name}/vm", **more)
        self.vm.start()

    def up(self, timeout=90):
        self.vm.wait_agent(timeout)
        self.sign_in_screen()

    def connect(self):
        """The computer gets the address and the key of this scenario, as a published ISO has them, and a clock that runs faster"""
        self.hub.system = self.sh(". /etc/os-release; echo $VERSION_ID")
        self.old = self.version("maxos-base")
        if self.name == "last":  # a published MaxOS: only the address and the key are those of the test
            self.vm.push(self.hub.dir + "/release/maxos.gpg", "/usr/share/keyrings/maxos.gpg")
            self.sh(f"sed -i 's|\"address\": .*|\"address\": \"http://10.0.2.2:{self.port}/maker/maxos/releases\",|' /usr/share/maxos/repository.json; /usr/lib/maxos/update-sources")
        elif self.name != "watch":  # that one asks the real servers
            self.vm.push(self.hub.release(FIRST), "/root/release.deb")
            self.sh("MAXOS_COPY=1 dpkg -i /root/release.deb")
        self.sh("mkdir -p /etc/systemd/system/maxos-update.timer.d; printf '[Timer]\\nOnActiveSec=\\nOnActiveSec=2s\\nOnUnitInactiveSec=15s\\nAccuracySec=1s\\nRandomizedDelaySec=0\\n' > /etc/systemd/system/maxos-update.timer.d/test.conf")
        self.settings(QuietAfter=99999)
        self.sh("mkdir -p /home/alex/Documents /home/alex/.config/maxos; touch /home/alex/.config/maxos/welcomed; for i in $(seq 200); do head -c 20000 /dev/urandom > /home/alex/Documents/file$i; done; echo 'My letter' > /home/alex/Documents/letter.txt; chown -R alex: /home/alex; sync")
        self.mine = self.personal()

    def publish(self, build, **more):
        """Puts a release on the server. The first look comes after that: the next one would be a day later."""
        self.hub.publish(build, **more)
        time.sleep(3)  # the clocks of the two computers differ a little, and nothing may be signed in the future
        if not self.ticking:
            self.ticking = True
            self.sh("systemctl daemon-reload; systemctl restart maxos-update.timer")

    def settings(self, **values):
        self.sh("mkdir -p /etc/maxos; touch /etc/maxos/update.conf; " + "; ".join(f"sed -i '/^{k}=/d' /etc/maxos/update.conf; echo '{k}={v}' >> /etc/maxos/update.conf" for k, v in values.items()))

    def personal(self):
        return self.sh("cd /home/alex/Documents && cat * | sha256sum | cut -c1-20; ls | wc -l")

    def state(self):
        return json.loads(self.sh("cat /var/lib/maxos/updates/state.json 2>/dev/null || echo '{}'") or "{}")

    def history(self):
        return json.loads(self.sh("cat /var/lib/maxos/updates/history.json 2>/dev/null || echo '[]'") or "[]")

    def looked(self):
        """The state after one more look. When the timer's own is just running, that one counts."""
        self.sh("maxos-update at-once", timeout=110)
        self.until("The end of the look", lambda: self.state().get("stage") != "looking", 90, 0.5)
        return self.state()

    def stage(self, wanted, timeout=100):
        def there():
            s = self.state()
            self.last = json.dumps({k: s.get(k) for k in ("stage", "part", "text", "waiting", "problem")})
            return s.get("stage") == wanted
        self.until(f"The stage {wanted}", there, timeout, 0.7)
        if wanted == "ready":  # the number of the copy that was made
            self.copy = self.sh("btrfs subvolume list / | awk '$NF == \"@next\" {print $2}'")

    def boot_id(self):
        try:
            return self.sh("cat /proc/sys/kernel/random/boot_id", timeout=4)
        except VMError:
            return ""

    def unlock(self):
        """The passphrase of an encrypted disk"""
        if self.options.get("disk") == "encrypted":
            self.passphrase()

    def restarts(self, before, timeout=100):
        self.until("The restart", lambda: self.boot_id() not in ("", before), timeout, 1)

    def restart(self, timeout=100):
        before = self.boot_id()
        self.vm.run("(sleep 0.3; systemctl reboot) > /dev/null 2>&1 &", timeout=10)
        wait(4)
        self.unlock()
        self.restarts(before, timeout)
        self.sign_in_screen()

    def enter(self):
        """Signs in, and gives the desktop the time to prove itself"""
        wait(1.5)
        self.type(PASSWORD)
        self.until("The desktop", lambda: self.sh("test -e /run/user/1000/maxos-ready && echo yes") == "yes", 40)

    def version(self, name):
        return self.sh(f"dpkg-query -W -f '${{Version}}' {name} 2>/dev/null")

    def healthy(self, when="afterwards"):
        failed = self.sh("systemctl --failed --no-legend --plain")
        self.check(f"No service failed {when}", not failed, failed)
        self.check(f"The personal files are untouched {when}", self.personal() == self.mine, self.personal())

    def done(self):
        """The new version is there and confirmed"""
        self.until("The confirmation", lambda: self.state().get("stage") == "idle" and self.history() and self.history()[0]["result"] == "installed", 60, 1)
        self.healthy()

    # ------------------------------------------------------------ Scenarios
    def good_release(self, build=SECOND, **more):
        """A new version with a new file, a changed setting of the system and a security fix"""
        self.hub.release(build, self.hub.number(1), {"notes": ["A calmer desktop"], "performance": [{"what": "Memory at rest", "before": "419 MB", "after": "411 MB"}]}, **more)
        self.hub.package("maxos-base", build, lambda f: write(f + "/usr/share/maxos/test-file", "new\n"), {"MaxOS-Security": "yes"})

    def alone(self):
        """Nobody touches the computer: it finds, loads, checks and prepares the update, restarts itself and works"""
        self.good_release()
        self.publish(SECOND, version=self.hub.number(1))
        before = self.boot_id()
        self.settings(QuietAfter=30)
        began = time.time()
        self.restarts(before, 170)
        self.numbers["from the start to the restart with the update (s)"] = round(time.time() - began)
        self.sign_in_screen()
        self.check("It installed the update and restarted without anybody", self.version("maxos-base").endswith(SECOND) and self.sh("cat /usr/share/maxos/test-file") == "new", self.version("maxos-base"))
        self.numbers["start with the update"] = self.sh("systemd-analyze | head -n 1")
        self.shot("1-after-the-update")
        self.enter()
        self.done()
        self.shot("2-desktop")
        entry = self.history()[0]
        self.check("The history says what changed", entry["version"] == self.hub.number(1) and entry["notes"] == ["A calmer desktop"] and {p["name"] for p in entry["packages"]} == {"maxos-base", "maxos-release"}, entry)
        self.check("The security fix is marked as one", [p["security"] for p in entry["packages"] if p["name"] == "maxos-base"] == [True], entry)
        self.check("Downloads and copies are gone", self.sh("ls /var/lib/maxos/updates/packages/*.deb /boot/next /boot/trial.json 2>/dev/null; btrfs subvolume list / | grep -E '@next|@failed|@now'") == "")
        self.check("The version before is kept as a restore point", "Before the last update" in self.sh("maxos-restore list"))
        self.check("The version is shown", self.sh("grep ^PRETTY /etc/os-release") == f'PRETTY_NAME="MaxOS {self.hub.number(1)}"')
        self.restart()
        self.check("It stays after another restart", self.version("maxos-base").endswith(SECOND) and "maxos.update" not in self.sh("cat /proc/cmdline"))
        # Going back to the version before, as somebody would do in Settings
        self.sh("maxos-update undo")
        self.restart()
        wait(6)
        self.check("The last update can be taken back", self.version("maxos-base") == self.old and self.history()[0]["result"] == "taken back", self.version("maxos-base") + str(self.history()[:1]))
        self.sh("maxos-update automatic", timeout=100)
        wait(3)
        self.check("What was taken back does not come again by itself", self.state()["stage"] == "idle" and self.version("maxos-base") == self.old, self.state())
        self.healthy()

    def in_use(self):
        """Somebody works while the update comes, installs an app and changes things meanwhile"""
        self.enter()
        wait(3)
        self.vm.push(HERE + "/busy.py", "/root/busy.py", 0o755)
        quiet = json.loads(self.sh("python3 /root/busy.py 12", timeout=60))
        self.good_release()
        self.hub.package("maxos-wineapps", SECOND, lambda f: write(f + "/usr/share/maxos/big", os.urandom(24 << 20).hex()))
        self.publish(SECOND, version=self.hub.number(1))
        self.until("The work", lambda: self.state().get("stage") in ("downloading", "preparing"), 60, 0.2)
        busy = json.loads(self.sh("python3 /root/busy.py 12", timeout=60))
        self.numbers["work of a program with all processors, alone / during the update"] = f"{quiet['work']} / {busy['work']}"
        self.numbers["longest frame of a game that needs one processor (ms), alone / during the update"] = f"{quiet['worst']} / {busy['worst']}"
        self.check("A program that uses all processors keeps at least 85 % of its speed", busy["work"] > quiet["work"] * 0.85, (quiet, busy))
        self.stage("ready")
        app = self.hub.package("maxos-usb-maker", "app", None, {"Depends": None}, version="9.9")
        self.vm.push(app, "/root/app.deb")
        self.sh("dpkg -i /root/app.deb; useradd -m -s /bin/bash sam; echo 'sam:secret34' | chpasswd; echo '192.168.1.9 printer' >> /etc/hosts; echo 'More text' >> /home/alex/Documents/letter.txt")
        self.mine = self.personal()
        self.until("The end of the prepared update", lambda: self.state()["stage"] != "ready", 30)
        self.check("A prepared update that no longer fits is taken back", "maxos.update" not in self.sh("cat /boot/grub/grub.cfg"), self.state())
        self.stage("ready", 120)
        self.sh("printf '[connection]\\nid=Home\\ntype=wifi\\n' > /etc/NetworkManager/system-connections/Home.nmconnection; chmod 600 /etc/NetworkManager/system-connections/Home.nmconnection; echo 'sam:other567' | chpasswd")
        password = self.sh("grep ^sam: /etc/shadow")
        self.restart()
        wait(3)
        self.check("The update is in place", self.version("maxos-base").endswith(SECOND), self.version("maxos-base"))
        self.check("The app from meanwhile is there", self.version("maxos-usb-maker") == "9.9")
        self.check("The person, the password, the network and the setting from meanwhile are there", self.sh("grep ^sam: /etc/shadow; grep printer /etc/hosts; ls /etc/NetworkManager/system-connections; ls -d /home/sam").split("\n") == [password, "192.168.1.9 printer", "Home.nmconnection", "/home/sam"], self.sh("cat /var/lib/maxos/updates/switch.log"))
        self.enter()
        self.done()

    def undone(self, what, timeout=170):
        """After a failed start: the version before, by itself"""
        self.until("The way back", lambda: self.history() and self.history()[0]["result"] == "undone" and "maxos.undo" in self.sh("cat /proc/cmdline"), timeout, 1.5)
        self.sign_in_screen()
        self.check(f"{what}: the version before is back by itself", self.version("maxos-base") == self.old and self.sh("cat /usr/share/maxos/test-file") == "", self.version("maxos-base"))
        # A new @next with another number is fine: the updates without the bad one are already being prepared
        left = self.sh(f"btrfs subvolume list / > /run/list; grep -E '^ID {self.copy or 'none'} |@failed|@now' /run/list; grep -q '@next$' /run/list || ls -d /boot/next 2>/dev/null; "
                       "ls -d /boot/trial.json 2>/dev/null; grub-editenv /boot/grub/grubenv list | grep trial")
        self.check("Nothing is left of the failed one", left == "", left)
        self.check("MaxOS says what happened", "went back" in self.history()[0].get("why", ""), self.history()[0])

    def sign_in_broken(self):
        """The new sign-in screen does not start"""
        self.good_release()
        self.hub.package("maxos-session", SECOND, lambda f: write(f + "/usr/lib/maxos/greeter-session", "#!/bin/sh\nexit 1\n", 0o755))
        self.publish(SECOND, version=self.hub.number(1))
        self.stage("ready")
        before = self.boot_id()
        self.vm.run("(sleep 0.3; systemctl reboot) > /dev/null 2>&1 &", timeout=10)
        self.restarts(before)
        self.undone("The sign-in screen is broken")
        wait(3)
        self.enter()
        self.healthy()
        self.sh("maxos-update automatic", timeout=100)
        self.check("The failed version is not tried again by itself", self.state()["stage"] == "idle" and "src:maxos-session" in self.state().get("skip", {}), self.state())
        # The next version is fine
        self.good_release(THIRD)
        self.hub.package("maxos-session", THIRD)
        self.publish(THIRD, version=self.hub.number(1))
        self.sh("maxos-update at-once", timeout=110)
        self.stage("ready", 5)
        self.restart()
        self.enter()
        self.done()
        self.check("The repaired version after it arrives", self.version("maxos-session").endswith(THIRD), self.version("maxos-session"))

    def desktop_broken(self):
        """The sign-in screen works, but every desktop closes at once"""
        self.good_release()
        self.hub.package("maxos-session", SECOND, lambda f: write(f + "/usr/bin/maxos-session", "#!/bin/sh\nexit 1\n", 0o755))
        self.publish(SECOND, version=self.hub.number(1))
        self.stage("ready")
        self.restart()
        wait(6)
        for _ in range(3):  # the person tries it again
            self.type(PASSWORD)
            wait(6)
        self.undone("The desktop is broken")
        wait(3)
        self.enter()
        self.healthy()

    def kernel(self, build, damage):
        """A kernel with a new number, made from the installed one. Debian splits it into several packages."""
        old, new, version = self.sh("uname -r"), "7.99.1+test-amd64", "7.99.1-1"
        names = [f"linux-{kind}-{tail}" for kind in ("base", "binary", "modules", "image") for tail in (old, "amd64")]
        cache = "/var/cache/maxos/apt"  # of the build, or else from Debian
        if not glob.glob(f"{cache}/linux-image-{old}_*.deb"):
            cache = WORK + "/kernel"
            os.makedirs(cache, exist_ok=True)
            for name in names:  # not all of them exist
                subprocess.run(["apt-get", "download", "-qq", f"{name}/{CODENAME}-backports"], cwd=cache, env=CLEAN, stderr=subprocess.DEVNULL, check=False)

        def change(folder):
            """Everything that carries the number"""
            for file in ("control", "postinst", "preinst", "prerm", "postrm"):
                path = f"{folder}/DEBIAN/{file}"
                if os.path.exists(path):
                    with open(path, encoding="utf-8") as f:
                        text = re.sub(rf"\(= {re.escape(was)}\)", f"(= {version})", f.read().replace(old, new))
                    write(path, text, os.stat(path).st_mode & 0o777)
            for file in (f"{folder}/DEBIAN/md5sums", f"{folder}/usr/share/lintian", f"{folder}/usr/share/bug"):
                shutil.rmtree(file) if os.path.isdir(file) else os.path.exists(file) and os.remove(file)
            for base, folders, files in os.walk(folder, topdown=False):
                for name in folders + files:
                    if old in name:
                        os.rename(f"{base}/{name}", f"{base}/{name.replace(old, new)}")
            modules = f"{folder}/usr/lib/modules"
            if os.path.isdir(f"{modules}/{new}"):
                for name in ("sound", "drivers/net", "drivers/gpu", "drivers/media", "drivers/iio", "drivers/staging", "drivers/infiniband"):
                    shutil.rmtree(f"{modules}/{new}/kernel/{name}", ignore_errors=True)
                if os.path.exists(f"{modules}/{new}/vmlinuz"):
                    damage(f"{modules}/{new}/vmlinuz")
        for name in names:
            found = glob.glob(f"{cache}/{name}_*.deb")
            if found:
                file = max(found, key=os.path.getmtime)
                was = os.path.basename(file).split("_")[1].replace("%3a", ":")
                self.hub.package(name.replace(old, new), build, change, {"Source": "linux (7.99.1-1)" if "modules" in name else "linux-signed-amd64 (7.99.1+1)"}, version=version, base=file)
        self.sh("printf 'Package: linux-*\\nPin: release o=MaxOS\\nPin-Priority: 1000\\n' > /etc/apt/preferences.d/10test")

    def kernel_blind(self):
        """The new kernel starts but doesn't find the disk (its drivers don't fit)"""
        self.good_release()
        self.kernel(SECOND, lambda path: None)
        self.publish(SECOND, version=self.hub.number(1))
        self.stage("ready", 170)
        before = self.boot_id()
        self.vm.run("(sleep 0.3; systemctl reboot) > /dev/null 2>&1 &", timeout=10)
        self.restarts(before, 170)
        self.undone("The kernel does not find the disk")
        self.check("The kernel before is in use", self.sh("uname -r; ls /boot | grep -c vmlinuz").split() == [self.sh("ls /boot | grep vmlinuz | cut -c9-"), "1"], self.sh("uname -r; ls /boot"))
        self.stage("ready", 120)
        self.check("The other updates come without the kernel", not [p for p in self.state()["plan"]["packages"] if p["name"].startswith("linux-image")], self.state()["plan"])
        self.restart()
        self.enter()
        self.done()
        self.check("They are in place, the kernel is not", self.version("maxos-base").endswith(SECOND) and self.version("linux-image-7.99.1+test-amd64") == "", self.version("maxos-base"))

    def kernel_refused(self):
        """Secure Boot refuses the new kernel, or its file is damaged: GRUB can't even load it"""
        self.good_release()

        def damage(path):
            with open(path, "r+b") as f:
                f.seek(3 << 20)
                f.write(os.urandom(4096))
        self.kernel(SECOND, damage)
        self.publish(SECOND, version=self.hub.number(1))
        self.stage("ready", 170)
        before = self.boot_id()
        self.vm.run("(sleep 0.3; systemctl reboot) > /dev/null 2>&1 &", timeout=10)
        wait(12)
        self.shot("1-refused")
        self.restarts(before, 120)
        self.undone("The kernel is refused")
        self.check("Secure Boot is on", "SecureBoot enabled" in self.sh("mokutil --sb-state"))
        self.enter()
        self.healthy()

    def older_kernel(self, headers=False):
        """The computer was off for some weeks: it has the kernel of that time, from Debian's archive of every day"""
        today, folder = self.sh("uname -r"), f"{WORK}/{self.name}-old"
        for days in (40, 80, 120):
            shutil.rmtree(folder, ignore_errors=True)
            for part in ("lists/partial", "cache/archives/partial"):
                os.makedirs(f"{folder}/{part}")
            day = time.strftime("%Y%m%dT000000Z", time.gmtime(time.time() - days * 86400))
            write(folder + "/list", f"deb [check-valid-until=no signed-by=/usr/share/keyrings/debian-archive-keyring.gpg] https://snapshot.debian.org/archive/debian/{day} {CODENAME}-backports main\n")
            apt = ["-o", f"Dir::Etc::sourcelist={folder}/list", "-o", "Dir::Etc::sourceparts=/dev/null", "-o", "Dir::Etc::preferencesparts=/dev/null", "-o", f"Dir::State::lists={folder}/lists", "-o", f"Dir::Cache={folder}/cache", "-o", "Acquire::Retries=5"]
            do("apt-get", *apt, "update", "-qq")
            old = re.search(r"(?m)^Depends:.*?linux-image-([^\s,]+)", do("apt-cache", *apt, "show", "linux-image-amd64"))[1]
            if old != today:
                break
        number = old.removesuffix("-amd64")
        names = [f"linux-{kind}-{tail}" for kind in ("base", "binary", "modules", "image") for tail in (old, "amd64")]
        for name in names + ([f"linux-headers-{old}", f"linux-headers-{number}-common", f"linux-kbuild-{number}", "linux-headers-amd64"] if headers else []):
            subprocess.run(["apt-get", *apt, "download", "-qq", name], cwd=folder, env=CLEAN, stderr=subprocess.DEVNULL, check=False)  # not all of them exist
        self.sh("mkdir -p /root/old")
        for file in glob.glob(folder + "/*.deb"):
            self.vm.push(file, "/root/old/" + os.path.basename(file))
        shutil.rmtree(folder)
        code, out, err = self.vm.run(f"export MAXOS_NO_POINT=1 DEBIAN_FRONTEND=noninteractive; apt-get -q update; cd /root/old && dpkg -i --force-downgrade *.deb; "
                                     "kept=$(for f in *.deb; do dpkg-deb -f $f Package; done | grep -v '[0-9][.]'); apt-mark hold $kept; "  # or apt would renew them at once
                                     f"apt-get -y -q --no-install-recommends --fix-broken install && apt-get -y -q purge $(dpkg-query -W -f '${{Package}}\\n' 'linux-*-{today}') && update-grub; apt-mark unhold $kept", timeout=400)
        # On a real computer only the package that always means the newest kernel was asked for by somebody
        self.sh("rm -rf /root/old; rm -f /run/maxos/packages-changed; apt-mark auto $(dpkg-query -W -f '${Package}\\n' 'linux-*-[0-9]*' 'linux-modules-amd64' 'linux-base-amd64')")
        self.restart()
        wanted = ["linux-image-amd64"] + (["linux-headers-amd64"] if headers else [])
        there = {name: self.sh(f"dpkg-query -W -f '${{Status}} ${{Version}}' {name}") for name in wanted}
        fits = all(said.startswith("install ok installed " + old.split("+")[0] + "-") for said in there.values())
        self.check(f"The computer has the older kernel {old}", self.sh("uname -r") == old and fits, f"{there} {code} {out[-300:]} {err[-300:]}")
        return old, today

    def kernel_real(self):
        """Debian's own update of the kernel, there and back"""
        old, today = self.older_kernel()
        self.publish(FIRST)
        self.stage("ready", 600)
        self.check("Debian's kernel is among the updates", [p for p in self.state()["plan"]["packages"] if p["name"] == f"linux-image-{today}"], [p["name"] for p in self.state()["plan"]["packages"]])
        self.restart()
        self.enter()
        self.done()
        # apt never removes the kernel that was running. It goes with the next update of the kernel.
        self.check("Today's kernel is in use, and only the one before it is still there", self.sh("uname -r; ls /usr/lib/modules").split() == [today, *sorted((old, today))], self.sh("uname -r; ls /boot /usr/lib/modules"))
        self.numbers["start with the new kernel"] = self.sh("systemd-analyze | head -n 1")
        self.sh("maxos-update undo")
        self.restart()
        wait(6)
        self.check("Going back brings the older kernel back", self.sh("uname -r") == old, self.sh("uname -r; ls /boot"))
        self.healthy()

    def driver(self):
        """A computer with a card from NVIDIA gets the driver by itself, and with the next kernel it is built again"""
        # The kernel waits first, as if Debian had published it a week later
        held = json.dumps({"skip": {f"src:{n}": {"from": "7", "until": "2999-01-01"} for n in ("linux", "linux-signed-amd64")}})
        self.sh(f"mkdir -p /var/lib/maxos/updates; echo '{held}' > /var/lib/maxos/updates/state.json")
        self.sh("systemctl disable --now maxos-update.timer")  # nothing must look before everything is in place
        old, today = self.older_kernel(headers=True)
        # No virtual machine has such a card, so the program that looks for one is replaced. All the rest is real.
        fake = self.hub.dir + "/maxos-drivers"
        write(fake, """#!/bin/sh
offer='"nvidia-current"'
[ ! -d /var/lib/dkms/nvidia ] || offer=null
echo "{\\"computer\\": {\\"secure_boot\\": false}, \\"devices\\": [{\\"offer\\": $offer}]}"
""")
        self.vm.push(fake, "/usr/bin/maxos-drivers", 0o755)
        self.publish(FIRST)
        self.sh("systemctl enable --now maxos-update.timer")
        self.stage("ready", 1200)
        plan = self.state()["plan"]
        self.check("The driver is part of the update, without anybody asking for it", plan["drivers"] == ["nvidia-current"] and not [p for p in plan["packages"] if p["name"].startswith("linux-image")], plan)
        self.restart()
        self.enter()
        self.done()
        version = self.sh("modinfo -F version nvidia")
        self.check("NVIDIA's driver is there for this kernel, and no other kernel came with it", version and self.sh("uname -r; ls /usr/lib/modules").split() == [old, old], self.sh("uname -r; dkms status; ls /usr/lib/modules"))
        self.numbers["driver"] = f"NVIDIA {version}"
        self.sh("""python3 -c "import json; p='/var/lib/maxos/updates/state.json'; s=json.load(open(p)); s['skip']={}; json.dump(s, open(p,'w'))" """)
        self.sh("maxos-update at-once", timeout=1200)
        self.stage("ready", 5)
        self.restart()
        self.enter()
        self.done()
        self.check("With the new kernel the driver was built again", self.sh("uname -r") == today and self.sh("modinfo -F version nvidia") == version, self.sh("uname -r; dkms status; ls /usr/lib/modules"))

    def rehearsal(self):
        """The new desktop program is broken. The rehearsal finds that before anybody meets it."""
        desktop = self.version("maxos-desktop")  # only what changed is built anew, so every package has its own number
        self.good_release()
        self.hub.package("maxos-desktop", SECOND, lambda f: write(f + "/usr/libexec/maxos/maxos-desktop", "#!/bin/sh\necho broken >&2\nexit 1\n", 0o755))
        self.publish(SECOND, version=self.hub.number(1))
        self.until("The refusal", lambda: self.history() and self.history()[0]["result"] == "failed", 120, 1)
        self.check("The broken desktop is refused", "desktop" in self.history()[0]["why"], self.history()[0])
        seen = {"desktop": self.version("maxos-desktop"), "menu": self.sh("grep -c maxos.update /boot/grub/grub.cfg"), "copy": self.sh("btrfs subvolume list / | grep @next")}
        self.check("The computer is as before", seen == {"desktop": desktop, "menu": "0", "copy": ""}, seen)
        before = self.sh("maxos-restore list | grep -c .")
        self.check("The restore point made for it is gone", before == "0" or "Before the update" not in self.sh("maxos-restore list"), self.sh("maxos-restore list"))
        self.restart()
        self.enter()
        self.healthy()

    def cut(self, delay=0.0):
        """The power goes off"""
        wait(delay)
        self.vm.kill()
        wait(0.5)
        self.start()

    def cut_at_the_exchange(self, delay):
        """The computer starts, and that long after the initramfs has opened the disk the power goes off"""
        self.start()

        def opened():
            with open(f"{WORK}/{self.name}/vm/serial.log", encoding="utf-8", errors="replace") as f:
                return "first mount of filesystem" in f.read()
        self.until("The disk", opened, 60, 0.01)
        wait(delay)
        self.vm.kill()

    def power(self):
        """The power goes off while an app is installed, while the update loads, while it installs into the copy, while it exchanges the system and on the way back"""
        self.sh("sed -i 's/loglevel=3/loglevel=7 console=ttyS0 console=tty0/' /etc/default/grub.d/*.cfg && update-grub")
        self.sh("systemctl disable maxos-update.timer; sync")  # after the first power cut, nothing may look before there is something to find
        slow = "#!/bin/sh\n[ -e /root/second ] || { touch /root/second; sync; sleep 60; }\n"
        self.vm.push(self.hub.package("maxos-usb-maker", "app", lambda f: write(f + "/DEBIAN/postinst", slow, 0o755), {"Depends": None}, version="9.9"), "/root/app.deb")
        self.vm.run("(setsid dpkg -i /root/app.deb > /dev/null 2>&1 &)", timeout=10)
        self.until("The installation of an app", lambda: self.sh("ls /root/second"), 30, 0.3)
        self.cut()
        self.up()
        self.check("A power cut left a half-installed app", "maxos-usb-maker" in self.sh("dpkg --audit"), self.sh("dpkg --audit"))
        self.good_release()
        self.hub.package("maxos-wineapps", SECOND, lambda f: write(f + "/usr/share/maxos/big", os.urandom(6 << 20).hex()))
        self.hub.knob("slow", 1500)
        self.sh("systemctl enable maxos-update.timer; sync")
        self.publish(SECOND, version=self.hub.number(1))
        self.until("The download", lambda: self.state().get("stage") == "downloading" and self.state().get("part", 0) > 0.25, 90, 0.2)
        self.sh("sync")  # the disk writes twice a minute, and this download only takes a few seconds
        self.cut()
        self.hub.knob("slow", None)
        self.up()
        self.check("After a power cut while it loads everything works", self.version("maxos-base") == self.old)
        self.until("The copy", lambda: self.state().get("stage") == "preparing" and self.state().get("part", 0) > 0.1, 120, 0.1)
        self.cut()
        self.up()
        self.check("After a power cut while it installs everything works", self.version("maxos-base") == self.old)
        self.check("The interrupted download went on where it was", re.search(r"range=bytes=\d{5,}-", self.hub.log()), self.hub.log()[-600:])
        self.stage("ready", 150)
        self.check("The half-installed app was finished by itself", self.sh("dpkg --audit") == "" and self.version("maxos-usb-maker") == "9.9", self.sh("dpkg --audit"))
        self.sh("sync")
        self.vm.kill()
        # Every number is one power cut: that many seconds after the initramfs has opened the disk
        prepared, seen = self.disk, []
        for number, moments in enumerate(((0.12,), (0.3,), (0.5,), (0.8,), (0.4, 0.25), (1.2, 0.4))):
            self.disk = overlay(prepared, f"{WORK}/{self.name}-{number}.qcow2")
            for moment in moments:
                self.cut_at_the_exchange(moment)
            self.start()
            self.up(120)
            wait(4)
            version = self.version("maxos-base")
            new = version.endswith(SECOND)
            seen.append(new)
            left = self.sh("btrfs subvolume list / | grep -E '@next|@failed|@now'")
            if left and self.state()["stage"] in ("looking", "downloading", "preparing", "ready"):
                left = ""  # it knows that only the power was to blame, and prepares the update again already
            self.check(f"Power cut at {' and '.join(str(m) for m in moments)} s: the {'new' if new else 'old'} version works", version in (self.old, self.hub.full(SECOND)) and not left and (new or not self.sh("cat /usr/share/maxos/test-file")), f"{version} {left}")
            self.say(f"     {self.sh('grep -v ^\"  \" /var/lib/maxos/updates/switch.log | tail -n 4 | tr \"\\n\" \";\"')} {self.history()[:1]}")
            self.healthy(f"after power cut {number + 1}")
            if number < 5:
                self.sh("sync")
                self.vm.kill()
                os.remove(self.disk)
        self.numbers["power cuts at the exchange that ended with the new / the old version"] = f"{seen.count(True)} / {seen.count(False)}"
        if not self.version("maxos-base").endswith(SECOND):
            if self.history() and self.history()[0]["result"] == "undone":
                self.sh("rm /var/lib/maxos/updates/state.json")  # nobody waits two weeks here
            self.stage("ready", 150)
            self.restart()
        self.enter()
        self.done()
        self.check("In the end the update is in place", self.version("maxos-base").endswith(SECOND), self.version("maxos-base"))

    def line(self):
        """The connection breaks off, goes away and comes back"""
        self.good_release()
        self.hub.package("maxos-wineapps", SECOND, lambda f: write(f + "/usr/share/maxos/big", os.urandom(5 << 20).hex()))
        self.publish(SECOND, version=self.hub.number(1))
        self.hub.knob("cut", 3000)
        self.stage("ready", 150)
        ranges = re.findall(r"range=bytes=(\d+)-", self.hub.log())
        self.check("A download that broke off goes on where it was", any(int(n) > 1 << 20 for n in ranges), ranges)
        self.hub.knob("off", 1)
        self.good_release(THIRD)
        s = self.looked()
        self.check("Without a connection to MaxOS's server the prepared update stays", s["stage"] == "ready" and s.get("unreached"), s)
        self.vm.run("nmcli networking off", timeout=10)
        s = self.looked()
        self.check("Without internet as well", s["stage"] == "ready" and s["waiting"] == "offline", s)
        self.sh("nmcli networking on")
        self.restart()
        self.enter()
        self.done()

    def full(self):
        """The disk is nearly full"""
        self.good_release()
        self.ticking = True  # only by hand here
        self.publish(SECOND, version=self.hub.number(1))
        self.sh("systemctl stop maxos-update.timer; maxos-restore create 'An old state' --kind app; fallocate -l $(( $(df --output=avail -B1 / | tail -1) - 500000000 )) /home/alex/big; sync")
        self.sh("maxos-update at-once", timeout=110)
        s = self.state()
        self.check("It says how much space is missing, and changes nothing", s["stage"] == "idle" and "free space" in s.get("problem", "") and self.version("maxos-base") == self.old, s)
        self.sh("rm /home/alex/big; sync; btrfs filesystem sync /")
        self.sh("maxos-update at-once", timeout=110)
        self.stage("ready", 5)
        self.restart()
        self.enter()
        self.done()

    def night(self):
        """Somebody is signed in, has gone away and allows restarts at night"""
        self.enter()
        self.settings(Restart="night", QuietAfter=1, AwayAfter=60)
        self.good_release()
        self.publish(SECOND, version=self.hub.number(1))
        self.stage("ready")
        before = self.boot_id()
        self.sh("timedatectl set-ntp false; date -s 'tomorrow 02:10'")
        self.until("The sign that nobody is there", lambda: '"idle":true' in self.sh("loginctl list-sessions --json=short").replace(" ", ""), 330, 2)
        wait(40)  # it looks every 15 seconds here, and an hour is a minute
        self.check("It does not restart as long as somebody may come back", self.boot_id() == before)
        self.sh("systemd-run -q --unit=reason systemd-inhibit --what=shutdown --who=test --why='A disc is being written' sleep 55")
        wait(50)
        self.check("It respects a program that has a reason against it", self.boot_id() == before)
        self.restarts(before, 120)
        self.sign_in_screen()
        self.enter()
        self.done()

    def game(self):
        """Somebody plays while an update comes. It stands still until the game is over."""
        self.enter()
        wait(3)
        # Something that fills the screen, uses the processor and is a game, as far as the desktop can know
        self.sh("mkdir -p ~/.local/share/applications; printf '[Desktop Entry]\\nType=Application\\nName=Test game\\nExec=mpv --no-config --really-quiet --wayland-app-id=testgame --fs --loop-file=inf av://lavfi:testsrc2=size=1280x720:rate=60\\nCategories=Game;\\n' > ~/.local/share/applications/testgame.desktop", "alex")
        self.vm.push(HERE + "/busy.py", "/root/busy.py", 0o755)
        playing = lambda: self.sh("cat /run/user/1000/maxos-playing 2>/dev/null")  # noqa: E731

        def play():
            self.sh("maxos-shell do open:testgame", "alex")
            self.until("The game", playing, 20, 0.5)
            wait(5)  # the work stops within four seconds
        play()
        alone = json.loads(self.sh("python3 /root/busy.py 8", timeout=60))
        self.sh("pkill -x mpv")
        self.until("The end of the game", lambda: not playing(), 30, 0.5)
        self.good_release()
        self.hub.package("maxos-wineapps", SECOND, lambda f: write(f + "/usr/share/maxos/big", os.urandom(16 << 20).hex()))
        self.hub.knob("slow", 1500)
        self.publish(SECOND, version=self.hub.number(1))
        stood, slowest = [], alone
        for stage in ("downloading", "preparing"):
            self.until(f"The stage {stage}", lambda stage=stage: self.state().get("stage") == stage, 90, 0.2)
            play()
            before = self.state()
            now = json.loads(self.sh("python3 /root/busy.py 8", timeout=60))
            slowest = min(slowest, now, key=lambda x: x["work"])
            after = self.state()
            stood.append((stage, before["stage"], before["part"], after["stage"], after["part"], self.sh("systemctl show -p FreezerState --value maxos-update-work.service")))
            self.sh("pkill -x mpv")
            self.until("The end of the game", lambda: not playing(), 30, 0.5)
        self.hub.knob("slow", None)
        self.check("Loading and preparing stand still during a game", all(a == c == stage and b == d and frozen == "frozen" for stage, a, b, c, d, frozen in stood), stood)
        self.stage("ready")  # after the game it goes on by itself
        self.restart()
        self.enter()
        self.done()
        play()  # once more without an update, because other tests may run on this machine
        later = json.loads(self.sh("python3 /root/busy.py 8", timeout=60))
        self.numbers["work of a program beside a game, without an update / with one / without"] = f"{alone['work']} / {slowest['work']} / {later['work']}"
        self.numbers["longest frame beside a game (ms), without an update / with one / without"] = f"{alone['worst']} / {slowest['worst']} / {later['worst']}"
        self.check("A game loses no speed to an update", slowest["work"] > min(alone["work"], later["work"]) * 0.85, (alone, slowest, later))

    def engine(self):
        """The notes of the update program are damaged, and then the program itself has a mistake"""
        self.ticking = True  # only by hand here
        self.publish(FIRST)  # nothing new in there
        notes, bad = "/var/lib/maxos/updates/state.json", []
        for text in ("", "[]", "{", '{"skip": {}}', '{"stage": "no such thing", "part": null, "skip": null, "tries": null}'):
            self.sh(f"mkdir -p /var/lib/maxos/updates; printf %s {shlex.quote(text)} > {notes}")
            code, _, err = self.vm.run("maxos-update status && systemctl start maxos-update.service", timeout=100)
            if code or self.state().get("stage") not in ("idle", "ready") or not self.state().get("checked"):
                bad.append((text, err[-200:]))
        self.check("Damaged notes don't stop the updates", not bad, bad)
        before = self.sh("cd /etc/apt/sources.list.d; md5sum *; rm -f *")
        self.sh("maxos-update refresh", timeout=100)
        self.check("Deleted sources come back by themselves", "maxos.sources" in before and self.sh("cd /etc/apt/sources.list.d; md5sum *") == before, before)
        self.sh("""rm -f /boot/next/info.json; sed -i 's/^def one_run(by_hand):$/def one_run(by_hand):\\n    raise RuntimeError("a mistake")/' /usr/bin/maxos-update; grep -A1 '^def one_run' /usr/bin/maxos-update""")

        def today(folder):
            """All files as they are in the source: the last built package may be older than the test disk"""
            for where, _, names in os.walk(folder):
                for name in names:
                    if os.path.isfile(source := f"{SOURCE}/packages/maxos-tools/files/{name}"):
                        shutil.copy(source, f"{where}/{name}")
        self.hub.package("maxos-tools", SECOND, today)
        self.publish(SECOND)
        wanted, seen = self.hub.full(SECOND), []
        for n in range(1, 5):  # one after the other: in real life at least 45 minutes lie in between
            self.vm.run("systemctl reset-failed maxos-update.service; systemctl start maxos-update.service", timeout=60)  # systemd allows five starts in ten seconds
            self.until("The end of the repair", lambda n=n: self.sh("cat /var/lib/maxos/updates/crashes 2>/dev/null") == str(n) and self.sh("systemctl show -p ActiveState --value maxos-update-repair.service") not in ("activating", "active"), 100, 0.5)
            seen.append(self.version("maxos-tools") == wanted)
        self.check("When it crashes for the fourth time, the repaired version is fetched without it", seen == [False] * 3 + [True], (seen, self.sh("journalctl -b -u maxos-update-repair -o cat | tail -n 12")))
        self.sh("systemctl reset-failed maxos-update.service; systemctl start maxos-update.service", timeout=100)
        self.check("Then everything goes on as before", bool(self.state().get("checked")) and not self.sh("ls /var/lib/maxos/updates/crashes 2>/dev/null"),
                   (self.state(), self.sh("ls -la /var/lib/maxos/updates; cat /var/lib/maxos/updates/crashes; journalctl -b -u maxos-update -u maxos-update-repair -o cat | tail -n 40")))
        self.sh("systemctl reset-failed")
        self.healthy()

    def next_major(self):
        """Another generation of packages, one with a new name, one that goes and one that is new"""
        two, mine, last = FOURTH, self.hub.major, self.hub.number(9)
        following = {"version": f"{mine + 1}.0", "major": mine + 1, "debian": [CODENAME, CODENAME], "after": "2026-01-01"}
        self.hub.release(SECOND, last, following=following)
        self.publish(SECOND, version=last)
        # The list holds both generations, and computers with the first one only see theirs
        self.hub.release(two, f"{mine + 1}.0.0", {"notes": ["The next MaxOS"]}, consists=lambda names: sorted((set(names) - {"tree"}) | {"maxos-new", "maxos-wineapps2"}))
        new = f"{mine + 1}.0.0+maxos{mine + 1}.{two}"
        self.hub.package("maxos-base", two, lambda f: write(f + "/usr/share/maxos/test-file", "two\n"), version=new)
        self.hub.package("maxos-new", two, None, {"Depends": None, "Conflicts": None, "Provides": None, "Replaces": None}, version=new, base=self.hub.package("maxos-usb-maker", "x", None, {"Depends": None}))
        self.hub.package("maxos-wineapps2", two, None, {"Replaces": "maxos-wineapps", "Provides": "maxos-wineapps", "Conflicts": "maxos-wineapps"}, version=new, base=glob.glob(f"{REPO}/maxos-wineapps_*.deb")[0])
        self.hub.publish(two, version=f"{mine + 1}.0.0", beside=True)
        self.sh(f"printf 'Types: deb\\nURIs: https://example.invalid/apt\\nSuites: {CODENAME}\\nComponents: main\\nEnabled: no\\n' > /etc/apt/sources.list.d/other.sources")
        self.stage("ready")
        self.check(f"MaxOS {mine} first gets the last version of its own generation", [p["new"] for p in self.state()["plan"]["packages"]] == [f"{last}+maxos{mine}.{SECOND}"], self.state()["plan"]["packages"])
        self.restart()
        self.enter()
        self.done()
        self.stage("ready", 150)
        self.check(f"Then MaxOS {mine + 1} gets ready by itself", self.state()["plan"].get("next", {}).get("version") == f"{mine + 1}.0", self.state()["plan"])
        self.check(f"The running system still is MaxOS {mine}", self.version("maxos-base") == self.old)
        self.restart()
        self.enter()
        self.done()
        self.check(f"It is MaxOS {mine + 1} now", f'VERSION="{mine + 1}.0.0"' in self.sh("cat /etc/os-release") and self.version("maxos-base") == new, self.sh("cat /etc/os-release"))
        self.check("The renamed, the new and the dropped part", [bool(self.version(n)) and "ok installed" in self.sh(f"dpkg-query -W -f '${{Status}}' {n}") for n in ("maxos-wineapps2", "maxos-wineapps", "maxos-new", "tree")] == [True, False, True, False], self.sh("dpkg -l | grep -E 'maxos-|tree'"))
        self.sh("maxos-update undo")
        self.restart()
        wait(6)
        self.check("Even that can be taken back", f'VERSION="{last}"' in self.sh("cat /etc/os-release") and self.version("maxos-wineapps") != "", self.sh("cat /etc/os-release"))
        self.healthy()

    def encrypted(self):
        """The disk is encrypted: the way there and the way back start with the passphrase"""
        self.good_release()
        self.publish(SECOND, version=self.hub.number(1))
        self.stage("ready", 150)
        self.restart()
        self.enter()
        self.done()
        self.check("The update is in place", self.version("maxos-base") == self.hub.full(SECOND), self.version("maxos-base"))
        self.sh("maxos-update undo")
        self.restart()
        wait(6)
        self.check("It can be taken back", self.version("maxos-base") == self.old and self.history()[0]["result"] == "taken back", self.history()[:1])
        self.healthy()

    def by_hand(self):
        """A disk without snapshots (ext4): the update goes straight into the running system, and the power goes off meanwhile"""
        self.good_release()
        self.hub.package("maxos-wineapps", SECOND, lambda f: write(f + "/usr/share/maxos/big", os.urandom(20 << 20).hex()))
        self.publish(SECOND, version=self.hub.number(1))
        self.until("The installation", lambda: self.sh("ls /var/lib/dpkg/updates | head -n 1"), 150, 0.05)
        self.cut()
        self.up()
        self.say("     left behind: " + self.sh("ls /var/lib/dpkg/updates | wc -l; dpkg --audit | tail -n 3 | cut -c1-100").replace("\n", "; "))
        self.until("The end of the installation", lambda: self.state().get("stage") == "idle" and self.history() and self.history()[0]["result"] == "installed", 200, 1)
        self.check("After a power cut the installation is finished by itself", all(self.version(n) == self.hub.full(SECOND) for n in ("maxos-base", "maxos-wineapps")) and not self.sh("dpkg --audit; ls /var/lib/dpkg/updates"), self.sh("dpkg --audit; dpkg -l | grep maxos- | cut -c1-90"))
        self.check("It says that a restart is needed", (self.state().get("restart") or "").strip() == self.boot_id(), self.state())
        self.restart()
        self.enter()
        self.healthy()
        # What a power cut soon after "apt-get update" can leave behind. apt itself would not notice it for weeks.
        self.sh("systemctl stop maxos-update.timer; cd /var/lib/apt/lists && find . -maxdepth 1 -type f ! -name lock -exec truncate -s 0 {} +")
        self.sh("maxos-update at-once", timeout=300)
        size = int(self.sh("cat /var/lib/apt/lists/*_Packages | wc -c") or 0)
        self.check("Lists that were lost are loaded again", size > 20 << 20 and not self.state().get("problem"), (size, self.state()))
        # The power goes off later: all files are in place, and only the last step of a package is missing
        last = self.history()[0]["id"]
        self.good_release(THIRD)
        self.hub.package("maxos-wineapps", THIRD, lambda f: write(f + "/DEBIAN/postinst", "#!/bin/sh\n[ -e /root/late ] || { touch /root/late; sync; sleep 60; }\n", 0o755))
        self.publish(THIRD, version=self.hub.number(1))
        self.vm.run("(setsid maxos-update at-once > /dev/null 2>&1 &)", timeout=10)
        self.until("The last step of the installation", lambda: self.sh("ls /root/late 2>/dev/null"), 150, 0.1)
        self.cut()
        self.up()
        self.until("The end of the installation after the second power cut", lambda: self.state().get("stage") == "idle" and self.history()[0]["id"] != last, 200, 1)
        named = {p["name"] for p in self.history()[0]["packages"]}
        self.check("Then it is finished as well, and the history has it", self.history()[0]["result"] == "installed" and {"maxos-base", "maxos-wineapps"} <= named and self.version("maxos-wineapps") == self.hub.full(THIRD), self.history()[0])
        self.check("It says again that a restart is needed", (self.state().get("restart") or "").strip() == self.boot_id(), self.state())

    def apps(self):
        """Older versions of apps from Flathub, of an AppImage and of a Windows program are renewed while nobody asks for it"""
        self.enter()
        commits = re.findall(r"(?m)^\s+Commit: (\w+)", self.sh("flatpak remote-info --log flathub io.mpv.Mpv", timeout=60))
        self.sh(f"flatpak install -y --noninteractive flathub io.mpv.Mpv && flatpak update -y --noninteractive --commit={commits[1]} io.mpv.Mpv", timeout=600)
        with urllib.request.urlopen("https://api.github.com/repos/neovim/neovim/releases?per_page=12", timeout=30) as f:
            editors = [r["tag_name"] for r in json.load(f) if re.fullmatch(r"v[\d.]+", r["tag_name"])]
        self.sh(f"curl -sSL -o /tmp/nvim.appimage https://github.com/neovim/neovim/releases/download/{editors[1]}/nvim-linux-x86_64.appimage && app install -y /tmp/nvim.appimage", "alex", 200)
        self.sh("curl -sSL -o /tmp/7z.exe https://www.7-zip.org/a/7z2408-x64.exe && maxos-wine install --silent --kind exe --id 7zip.7zip --name 7-Zip --app-version 24.08 --switches /S /tmp/7z.exe", "alex", 300)

        def versions():
            has = {a["name"].split(" ")[0].lower(): a.get("version", "") for a in json.loads(self.sh("app list --json", "alex", 60).splitlines()[-1])}
            return {"mpv": self.sh("flatpak info -c io.mpv.Mpv"), "neovim": next((v for n, v in has.items() if "vim" in n), ""), "7-zip": has.get("7-zip", "")}
        before = versions()
        self.check("Three apps are there, each one version behind", before["mpv"] == commits[1] and before["neovim"] and before["7-zip"].startswith("24.08"), before)
        self.sh("maxos-update at-once", timeout=900)
        self.until("The end of the updates", lambda: self.sh("systemctl --user show -p ActiveState --value maxos-app-updates.service", "alex") not in ("active", "activating"), 600, 2)
        after = versions()
        self.numbers["apps before and after"] = f"{before} {after}"
        for name in before:
            self.check(f"{name} is new", after[name] and after[name] != before[name], (before[name], after[name]))
        self.check("Everything still starts", "NVIM" in self.sh("~/.local/share/maxos/appimages/*vim*.AppImage --version 2>&1 | head -n 1", "alex") and "7-Zip" in self.sh("maxos-wine run 'C:\\Program Files\\7-Zip\\7z.exe' 2>/dev/null | head -n 3", "alex", 90),
                   self.sh("ls ~/.local/share/maxos/appimages", "alex"))
        told = json.loads(self.sh("maxos-update status --json", "alex"))
        self.check("The history names them", {"flatpak", "appimage", "windows"} <= {e["kind"] if e["kind"] != "apps" else "flatpak" for e in told.get("apps_history", []) + [e for e in told.get("history", []) if e.get("kind") == "apps"]}, (told.get("apps_history"), told.get("history")))

    def firmware(self):
        """The firmware of a device, with the test device that the makers of fwupd provide"""
        # First beside a drive that a real Windows had locked: it would ask for its long key if the computer's firmware or Secure Boot lists changed
        from devices import bitlocker
        self.sh("fwupdmgr refresh --force", timeout=120)
        own = lambda: {d["Name"]: d.get("Version") for d in json.loads(self.sh("fwupdmgr get-devices --json"))["Devices"] if d.get("Plugin", "").startswith("uefi")}  # noqa: E731
        offered = [d["Name"] for d in json.loads(self.sh("fwupdmgr get-updates --json") or "{}").get("Devices", []) if d.get("Plugin", "").startswith("uefi")]
        before = own()
        self.say(f"     offered for this computer itself: {', '.join(offered) or 'nothing'}")
        locked = shutil.copy(bitlocker() + "/bitlk-aes-xts-128.img", f"{WORK}/{self.name}/locked.img")
        self.vm.cmd("blockdev-add", **{"driver": "raw", "node-name": "locked", "file": {"driver": "file", "filename": locked}})
        self.vm.cmd("device_add", driver="usb-storage", bus="xhci.0", drive="locked", id="locked")
        self.until("The locked drive", lambda: "BitLocker" in self.sh("lsblk -rno FSTYPE"), 20)
        self.sh("maxos-update at-once", timeout=600)
        self.check("Beside a drive with BitLocker, the computer's firmware and Secure Boot lists stay as they are", own() == before, (before, own()))
        self.vm.cmd("device_del", id="locked")
        self.until("The end of the drive", lambda: "BitLocker" not in self.sh("lsblk -rno FSTYPE"), 20)
        if offered:
            self.sh("maxos-update at-once", timeout=600)
            wrote = [e for e in self.history() if e.get("kind") == "firmware"]
            self.check("Without such a drive they are renewed", any(o in str(wrote) for o in offered), wrote)
        self.sh("apt-get update -q; apt-get install -y -q --no-install-recommends fwupd-tests; fwupdtool enable-test-devices; fwupdmgr enable-remote -y fwupd-tests; systemctl restart fwupd", timeout=120)
        version = lambda: next((d["Version"] for d in json.loads(self.sh("fwupdmgr get-devices --json"))["Devices"] if "Webcam" in d.get("Name", "")), "")  # noqa: E731
        before = version()
        self.sh("systemctl stop fwupd; maxos-update at-once", timeout=300)
        self.check("The firmware service doesn't stay in memory", self.sh("systemctl is-active fwupd") == "inactive")
        # The pretended device forgets its version together with the service; the record of what was installed stays
        done = json.loads(self.sh("fwupdmgr get-history --json"))["Devices"]
        new = next((d["Releases"][0]["Version"] for d in done if "Webcam" in d.get("Name", "") and d.get("UpdateState") in (2, "success")), "")
        self.check("The device has new firmware", before == "1.2.2" and new > before, (before, done))
        self.check("Nothing is sent to anybody about it", "reported" not in self.sh("fwupdmgr get-history --json | grep -A4 UpdateState; journalctl -b -u fwupd -o cat | grep -i report"))
        entry = next((e for e in self.history() if e.get("kind") == "firmware" and "Webcam" in str(e)), {})
        self.check("The history names it", entry.get("packages", [{}])[0].get("new") == new, self.history())
        self.sh("maxos-update set Firmware no; fwupdtool disable-test-devices")
        self.check("It can be switched off", "Firmware=no" in self.sh("cat /etc/maxos/update.conf"))

    def everything(self, online=False):
        """What a person does with MaxOS still works"""
        self.vm.push(HERE + "/check_guest.py", "/root/check_guest.py")
        code, out, err = self.vm.run("python3 /root/check_guest.py" + " --online" * online, timeout=600)
        self.check("All parts of the system work together", code == 0, "; ".join(line for line in out.splitlines() if not line.startswith("ok")) + err[-400:])

    def last(self):
        """Somebody with the last published MaxOS gets what was just built, together with today's updates of Debian"""
        built = dict(os.path.basename(f).split("_")[:2] for f in glob.glob(REPO + "/*.deb"))
        version, _, build = built["maxos-release"].partition("+maxos")
        self.publish(build.partition(".")[2], version=version, folder=REPO)
        self.stage("ready", 1500)
        self.numbers["packages that changed"] = len(self.state()["plan"]["packages"])
        self.restart()
        self.enter()
        self.done()
        wrong = {n: has for n, v in built.items() if (has := self.version(n)) and has != v}
        self.check("Everything is what was just built", not wrong, wrong)
        self.shot("1-desktop")
        self.everything()

    def watch(self):
        """What the servers offer today, on a computer with the last published MaxOS. The computer itself finds out what to leave out."""
        self.enter()
        before = self.weigh()
        self.settings(Channel=self.args.channel, QuietAfter=99999)
        self.sh("/usr/lib/maxos/update-sources")
        # Two days ahead of everybody: what is held back until then is tried here first
        self.sh("timedatectl set-ntp false; date -s '+2 days'; hwclock --systohc --utc || true")
        seen, blamed, known = 0, {}, {}
        for _ in range(5):
            self.sh("maxos-update at-once", timeout=2400)
            if self.state()["stage"] == "ready":
                this = self.boot_id()
                self.vm.run("(sleep 0.3; systemctl reboot) > /dev/null 2>&1 &", timeout=10)
                self.restarts(this, 300)
                with contextlib.suppress(Failed):  # when the new sign-in screen or desktop is broken, the computer goes back by itself
                    self.sign_in_screen()
                    self.enter()
                self.until("The result", lambda: self.state().get("stage") == "idle" and len(self.history()) > seen, 400, 2)
            past = [e for e in self.history() if not e.get("kind")]
            if len(past) <= seen:
                break  # nothing more is offered
            seen = len(past)
            if past[0]["result"] != "installed":  # the next try leaves out what is likely to blame, and shows whether that is right
                skip = self.state().get("skip") or {}
                blamed, known = {n: r for n, r in skip.items() if n not in known}, skip
                self.say(f"     {past[0]['result']}: {past[0].get('why', '')}")
        else:
            raise Failed("It does not come to an end")
        s = self.state()
        bad = [f"{e['result']}: {e.get('why', '')}" for e in past if e["result"] != "installed"]
        self.check("All servers answered", not s.get("unreached") and s.get("waiting") != "offline" and not s.get("problem"), s)
        self.check("What the servers offer today works", not bad, "; ".join(bad))
        for e in reversed(past):
            self.say(f"     {e['result']}: " + ", ".join(f"{p['name']} {p.get('new', '')}" for p in e.get("packages", []))[:900])
        place = "latest/download" if self.args.channel == "stable" else f"download/{self.args.channel}"
        with open(os.path.join(SOURCE, "release", "distribution.conf"), encoding="utf-8") as f:
            repository = os.environ.get("GITHUB_REPOSITORY") or re.search(r"(?m)^Repository=(\S+)", f.read())[1]
        with urllib.request.urlopen(f"https://github.com/{repository}/releases/{place}/Packages", timeout=60) as r:
            newest = dict(re.findall(r"(?m)^Package: (maxos-\S+)\n(?:[^\n]+\n)*?Version: (\S+)", r.read().decode()))
        older = {n: has for n, v in newest.items() if (has := self.version(n)) and has != v}
        self.check(f"MaxOS itself is the newest of the {self.args.channel} channel, {newest['maxos-release']}", bad or not older, older)
        if bad and blamed and past[0]["result"] == "installed":
            with open(f"{self.out}/hold.json", "w", encoding="utf-8") as f:
                json.dump({"skip": blamed}, f)
        if not self.sh("ls /run/user/1000/maxos-ready"):
            self.enter()
        after = self.weigh()
        self.numbers["memory two minutes after signing in, before and after (MB)"] = f"{before[0]} / {after[0]}"
        self.numbers["start, before and after (s)"] = f"{before[1]:.1f} / {after[1]:.1f}"
        self.check("The updates make MaxOS neither slower nor bigger", after[0] <= before[0] + 40 and after[1] <= before[1] * 1.5 + 2, f"{before} {after}")
        # Back to today, which the rest is about: the time service runs, and the store recommends something
        self.sh("date -s '-2 days'; hwclock --systohc --utc || true; timedatectl set-ntp true")
        self.everything(online=True)

    def weigh(self):
        """Memory in use two minutes after signing in, and how long the start took"""
        wait(120)
        start = self.sh("systemd-analyze | head -n 1")
        minutes, seconds = re.search(r"= (?:(\d+)min )?([\d.]+)s", start).groups()
        return int(self.sh("free -m | awk '/^Mem/ { print $3 }'")), int(minutes or 0) * 60 + float(seconds)

    def run(self):
        os.makedirs(self.out, exist_ok=True)
        began, error = time.time(), ""
        self.hub = Hub(self.name, self.port)
        try:
            overlay(self.args.disks[self.options["disk"]] if "disk" in self.options else self.args.disk, self.disk)
            os.makedirs(f"{WORK}/{self.name}/vm", exist_ok=True)
            self.start()
            self.unlock()
            self.up()
            self.connect()
            getattr(type(self), self.name.replace("-", "_"))(self)  # from the class, because "last" is also a text here
        except Exception as problem:  # noqa: BLE001 - every problem becomes part of the report
            error = str(problem) or type(problem).__name__
            self.check("The test reached its end", False, error)
            if not isinstance(problem, (Failed, VMError)):
                traceback.print_exc()
            self.save_log()
            try:
                with open(f"{self.out}/update.txt", "w", encoding="utf-8") as f:
                    f.write(self.vm.run("cat /var/lib/maxos/updates/state.json; echo; tail -n 60 /var/lib/maxos/updates/logs/*; cat /var/lib/maxos/updates/switch.log; grub-editenv /boot/grub/grubenv list; ls -R /boot | head -60; btrfs subvolume list /", timeout=20)[1])
            except Exception:  # noqa: BLE001
                pass
        finally:
            if self.vm:
                try:
                    self.shot("last")
                except Exception:  # noqa: BLE001
                    pass
                self.vm.kill()
            self.hub.close()
        good = all(c["ok"] for c in self.checks)
        if good:
            os.remove(self.disk)
            shutil.rmtree(self.hub.dir, ignore_errors=True)
        self.say(f"{'PASSED' if good else 'FAILED'} in {time.time() - began:.0f} s")
        return {"scenario": self.name, "about": self.options["about"], "ok": good, "seconds": round(time.time() - began), "checks": self.checks, "numbers": self.numbers, "error": error}


SCENARIOS = {
    "alone": {"about": "BIOS: nobody touches the computer; then the update is taken back", "firmware": "bios"},
    "in-use": {"about": "UEFI: somebody works, installs an app and changes things meanwhile", "cpus": 4, "memory": 4096},
    "sign-in-broken": {"about": "The new sign-in screen does not start"},
    "desktop-broken": {"about": "The new desktop closes after signing in", "firmware": "bios"},
    "kernel-blind": {"about": "The new kernel does not find the disk"},
    "kernel-refused": {"about": "Secure Boot refuses the new kernel", "firmware": "secureboot"},
    "kernel-real": {"about": "The kernel of some weeks ago is replaced by today's", "asked": True},
    "driver": {"about": "NVIDIA's driver comes by itself, and is built again for a new kernel", "asked": True, "cpus": 8, "memory": 4096},
    "apps": {"about": "Apps from Flathub, AppImages and Windows programs are renewed", "asked": True},
    "firmware": {"about": "Devices get new firmware, except where Windows would ask for the key of its drive", "firmware": "secureboot", "asked": True},
    "rehearsal": {"about": "The new desktop can't start: found before the restart"},
    "power": {"about": "Power cuts while it loads, installs and restarts"},
    "night": {"about": "Signed in, but away, and restarts at night are allowed"},
    "game": {"about": "Updates stand still while somebody plays", "cpus": 4, "memory": 4096},
    "engine": {"about": "The update program itself is damaged and repairs itself"},
    "line": {"about": "The connection breaks off, goes away and comes back"},
    "full": {"about": "A weak computer with 2 GB of memory, and the disk is nearly full", "firmware": "bios", "memory": 2048, "cpus": 2},
    "encrypted": {"about": "The disk is encrypted", "disk": "encrypted"},
    "by-hand": {"about": "A disk without snapshots; the power goes off while it installs", "disk": "by-hand"},
    "last": {"about": "The last published MaxOS gets what was just built", "asked": True, "cpus": 4, "memory": 4096},
    "watch": {"about": "The last published MaxOS asks the real servers", "asked": True, "cpus": 4, "memory": 4096},
    "next-major": {"about": "The next major version replaces this one, and can be taken back"},
}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("disk")
    p.add_argument("names", nargs="*", metavar="SCENARIO", help=", ".join(SCENARIOS))
    p.add_argument("--out", default=os.path.join(SOURCE, "out", "test-update"))
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--disks", default="/var/tmp/maxos-build/test")
    p.add_argument("--channel", default="stable", help="for watch")
    args = p.parse_args()
    args.disks = {n: path for n in ("encrypted", "by-hand") if os.path.exists(path := f"{args.disks}/{n}.qcow2")}
    names = [n for n in args.names if n in SCENARIOS] or [n for n, s in SCENARIOS.items() if not s.get("asked")]
    if unknown := set(args.names) - set(SCENARIOS):
        p.error(f"unknown: {', '.join(unknown)}")
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(args.out, exist_ok=True)
    for name in [n for n in names if (kind := SCENARIOS[n].get("disk")) and kind not in args.disks]:
        print(f"[{name}] left out: {args.disks or 'there is no folder'} has no such disk (tests/run.py ISO {name} --keep)", flush=True)
        names.remove(name)
    test_key()
    began = time.time()
    if args.disk.endswith(".iso"):
        disk = f"{WORK}/installed.qcow2"
        idle.install(argparse.Namespace(iso=args.disk, disk=disk, out=args.out, keep=True, jobs=1))
        args.disk = disk
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        results = list(pool.map(lambda n: Update(n, args, free_port(8100 + list(SCENARIOS).index(n))).run(), names))
    with open(os.path.join(args.out, "report.json"), "w", encoding="utf-8") as f:
        json.dump({"seconds": round(time.time() - began), "results": results}, f, indent=2)
    print()
    for r in results:
        print(f"{'PASSED' if r['ok'] else 'FAILED'}  {r['scenario']:<15} {r['about']}")
        for c in r["checks"]:
            if not c["ok"]:
                print(f"        FAIL {c['what']}: {c['detail']}")
        for key, value in r["numbers"].items():
            print(f"        {key}: {value}")
    sys.exit(0 if all(r["ok"] for r in results) else 1)


if __name__ == "__main__":
    main()
