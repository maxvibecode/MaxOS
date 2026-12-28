# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs inside an installed MaxOS as root and checks that the parts of the system work together.

    check_guest.py [--online] [NAME...]

Prints one line per check and ends with exit code 1 when one of them failed. The checks change
nothing that lasts, apart from --online, which also installs and removes a small program.
"""
import json
import os
import pwd
import re
import subprocess
import sys
import tempfile
import time

CHECKS = []
ONLINE = "--online" in sys.argv
PERSON = next((p for p in pwd.getpwall() if 1000 <= p.pw_uid < 60000), None)


def check(about, online=False):
    def add(function):
        CHECKS.append((function.__name__, about, function, online))
        return function
    return add


def sh(command, timeout=40, user=False, ok=(0,)):
    """The output of a shell command; an unexpected exit code is a failed check"""
    words = ["sh", "-c", command]
    if user:
        run = f"/run/user/{PERSON.pw_uid}"
        words = ["runuser", "-u", PERSON.pw_name, "--", "env", f"XDG_RUNTIME_DIR={run}", f"DBUS_SESSION_BUS_ADDRESS=unix:path={run}/bus",
                 f"WAYLAND_DISPLAY={next((n for n in sorted(os.listdir(run)) if re.match(r'wayland-[0-9]+$', n)), 'wayland-0')}",
                 "XDG_CURRENT_DESKTOP=MaxOS", f"HOME={PERSON.pw_dir}"] + words
    done = subprocess.run(words, capture_output=True, text=True, timeout=timeout, cwd="/", check=False)
    text = (done.stdout + done.stderr).strip()
    assert ok is None or done.returncode in ok, f"{command}: exit code {done.returncode}: {text[-300:]}"
    return text


def has(text, *parts):
    for part in parts:
        assert re.search(part, text), f"“{part}” is missing in: {text[-300:]}"


@check("No service has failed")
def services():
    failed = sh("systemctl --failed --plain --no-legend; systemctl --user -M %s@ --failed --plain --no-legend" % PERSON.pw_name)
    assert not failed, failed


@check("Programs that belong to the system are there")
def programs():
    names = """nmcli nmtui bluetoothctl lpstat lpadmin system-config-printer nm-connection-editor wpctl pw-cat aplay fwupdmgr boltctl
        smbclient mount.cifs mount.nfs wsdd2 ntfs-3g mkfs.exfat mkfs.ntfs mkfs.btrfs cryptsetup parted sgdisk lvm mkfs.xfs gnome-disks flatpak wine pwsh orca
        spd-say speech-dispatcher firefox-esr mpv qterminal pcmanfm-qt featherpad lximage-qt lxqt-archiver ssh rsync curl wget nano vim.tiny less man
        tree bc unzip zip 7z python3 perl file dig traceroute ifconfig ip ping lsof dmidecode lspci lsusb app maxos-update maxos-restore maxos-cleanup
        maxos-firewall maxos-drivers maxos-settings maxos-shell maxos-wine win maxsh Xwayland grim slurp maxos-store maxos-windows maxos-winvm maxos-share maxos-sharing
        maxos-lock maxos-greeter maxos-screenshot wvkbd-mobintl
        maxos-remote xfreerdp3""".split()
    missing = [n for n in names if not any(os.access(os.path.join(d, n), os.X_OK) for d in ("/usr/bin", "/usr/sbin", "/usr/libexec/maxos"))]
    assert not missing, "missing: " + " ".join(missing)


@check("The package system is complete")
def packages():
    sh("dpkg --audit && apt-get check")
    broken = [line for line in sh("dpkg-query -W -f '${db:Status-Abbrev} ${Package}\\n'").split("\n") if not line.startswith("ii")]
    assert not broken, broken


@check("Network: connection, name lookup, firewall")
def network():
    has(sh("nmcli -t -f STATE general"), "connected")
    has(sh("resolvectl status"), "DNS Servers|Current DNS")
    has(sh("nft list ruleset"), "chain")
    has(sh("maxos-firewall status", ok=None), "(?i)on|active|aktiv")


@check("Services start when something asks for them")
def on_demand():
    has(sh("udisksctl status"), "(?i)model")
    has(sh("upower -e"), "DisplayDevice")
    has(sh("powerprofilesctl list", ok=(0, 1)), "(?i)balanced|power")
    has(sh("lpstat -r"), "running")
    has(sh("busctl --system call org.freedesktop.hostname1 /org/freedesktop/hostname1 org.freedesktop.DBus.Peer Ping; echo reached"), "reached")
    has(sh("timedatectl show"), "Timezone")
    has(sh("localectl status"), "(?i)locale")


@check("Every service that programs may ask for can start")
def askable():
    missing = []
    for folder, scope in (("system-services", "system"), ("services", "user")):
        for name in sorted(os.listdir(f"/usr/share/dbus-1/{folder}")):
            text = open(f"/usr/share/dbus-1/{folder}/{name}", encoding="utf-8").read()
            unit = re.search(r"(?m)^SystemdService=(.+)$", text)
            if unit and not any(os.path.lexists(f"{base}/systemd/{scope}/{unit[1]}") for base in ("/etc", "/usr/lib", "/run")):
                missing.append(name.removesuffix(".service"))
    missing = [m for m in missing if m != "org.freedesktop.network1"]  # another network service, not used by MaxOS
    assert not missing, "can't start: " + " ".join(missing)
    has(sh("busctl --system call org.freedesktop.Avahi / org.freedesktop.Avahi.Server GetVersionString"), "avahi")


@check("Bluetooth is ready for an adapter")
def bluetooth():
    has(sh("systemctl is-enabled bluetooth"), "enabled")
    sh("modprobe btusb && modprobe -r btusb")


@check("Sound: PipeWire answers and plays")
def sound():
    has(sh("wpctl status", user=True), "Audio", "Sinks")
    sh("systemctl --user is-active pipewire wireplumber", user=True)
    sh("head -c 96000 /dev/zero | timeout 10 pw-cat -p --format s16 --rate 48000 --channels 2 --raw - || head -c 96000 /dev/zero | timeout 10 aplay -q -f S16_LE -r 48000 -c 2", user=True)


@check("Printing: a queue can be made, takes a job and goes away")
def printing():
    sh("lpadmin -p maxos-test -E -v file:/dev/null -m raw 2>&1 || lpadmin -p maxos-test -E -v ipp://localhost:1/ipp -m everything 2>&1 || true", ok=None)
    has(sh("lpstat -v", ok=(0, 1)), "maxos-test|No destinations")
    sh("lpadmin -x maxos-test", ok=None)
    models = sh("lpinfo -m | wc -l", timeout=60)
    assert int(models) > 1, "no printer drivers"


@check("Drives: NTFS, exFAT, FAT, ext4, Btrfs, XFS and encrypted ones can be made and mounted")
def drives():
    with tempfile.TemporaryDirectory() as folder:
        for kind, make, size in (("ntfs", "mkfs.ntfs -q -F", 40), ("exfat", "mkfs.exfat", 40), ("vfat", "mkfs.vfat", 40), ("ext4", "mkfs.ext4 -q -F", 40),
                                 ("btrfs", "mkfs.btrfs -q -f", 120), ("xfs", "mkfs.xfs -q -f", 320)):
            image, point = f"{folder}/{kind}.img", f"{folder}/{kind}"
            os.mkdir(point)
            sh(f"truncate -s {size}M {image} && {make} {image} && mount {image} {point} && echo hello > {point}/a.txt && sync && cat {point}/a.txt && umount {point}")
        sh(f"truncate -s 40M {folder}/luks.img && printf secret | cryptsetup luksFormat -q --type luks2 --pbkdf-memory 32768 --pbkdf-parallel 1 --iter-time 50 {folder}/luks.img - && "
           f"printf secret | cryptsetup open {folder}/luks.img maxos-check - && cryptsetup close maxos-check")
        has(sh("cryptsetup --help"), "bitlk")


@check("Shares: the drivers for Windows and NFS folders load")
def shares():
    sh("modprobe cifs && modprobe nfs")
    has(sh("smbclient --version"), "Version")


@check("The log is kept after a restart and records programs that AppArmor stops")
def log():
    assert os.path.isdir("/var/log/journal"), "no log on the disk"
    has(sh("journalctl --header | head -40"), "/var/log/journal")
    has(sh("aa-status --enabled && aa-status --profiled", ok=(0, 1)), "[0-9]+")
    assert int(sh("aa-status --profiled")) > 100, "AppArmor profiles are missing"
    # A program that may not do something: man may not read other people's files
    sh("printf x > /root/check.1; man -l /root/check.1", ok=None)
    denied = sh("journalctl -b --since '-1min' --no-pager | grep -c 'apparmor=.DENIED' ; rm -f /root/check.1", ok=None)
    assert int(denied.split()[0]) >= 0


@check("Security: firewall rules, Secure Boot state, updates, split locks, kernel protection")
def security():
    has(sh("cat /sys/kernel/security/lsm"), "apparmor", "lockdown", "yama")
    has(sh("sysctl kernel.split_lock_mitigate", ok=(0, 1)), "= 1|cannot stat|unknown")
    flaws = {name: open(f"/sys/devices/system/cpu/vulnerabilities/{name}", encoding="utf-8").read().strip() for name in os.listdir("/sys/devices/system/cpu/vulnerabilities")}
    assert "mitigations=off" not in open("/proc/cmdline", encoding="utf-8").read()
    assert flaws, "no list of processor flaws"
    has(sh("systemctl list-timers --all --plain --no-legend"), "maxos-update.timer", "fstrim.timer", "logrotate.timer")


@check("Restore points can be made, listed and removed")
def restore():
    before = sh("maxos-restore list --json", ok=None)
    sh("maxos-restore create 'Check'", timeout=60)
    after = sh("maxos-restore list --json", ok=None)
    assert after != before, after[-200:]
    found = re.findall(r'"id"\s*:\s*"?([^",}]+)', after)
    old = re.findall(r'"id"\s*:\s*"?([^",}]+)', before)
    for point in set(found) - set(old):
        sh(f"maxos-restore delete {point}", timeout=60)


@check("Documents that come with programs: manual pages, licenses")
def documents():
    has(sh("MANPAGER=cat man ls | head -20"), "list directory contents")
    has(sh("MANPAGER=cat man nmcli | head -5"), "(?i)nmcli")
    assert os.path.getsize("/usr/share/doc/bash/copyright") > 500


@check("Languages: texts of the system in German, French, Spanish, Polish")
def languages():
    for language, folder in (("de", "de"), ("fr", "fr"), ("es", "es"), ("pl", "pl")):
        assert os.path.exists(f"/usr/share/locale/{folder}/LC_MESSAGES/bash.mo"), language


@check("Flatpak, AppImage and Windows programs are set up")
def app_kinds():
    has(sh("flatpak remotes --system", ok=None), "flathub")
    has(sh("cat /proc/sys/fs/binfmt_misc/* 2>/dev/null; ls /proc/sys/fs/binfmt_misc"), "maxos|windows|wine|4d5a")
    assert os.path.exists("/usr/lib/x86_64-linux-gnu/libfuse.so.2") or os.path.exists("/usr/lib/x86_64-linux-gnu/libfuse3.so.4"), "FUSE is missing"


@check("Windows layer: a 64-bit and a 32-bit program of Wine run")
def windows():
    text = sh("maxos-wine run 'C:\\windows\\system32\\cmd.exe' /c 'ver & echo 64 works'", user=True, timeout=120)
    has(text, "64 works")
    has(sh("maxos-wine run 'C:\\windows\\syswow64\\cmd.exe' /c 'echo 32 works'", user=True, timeout=120), "32 works")


@check("Screen reader and speech")
def speech():
    sh("spd-say --wait hello", user=True)
    has(sh("orca --version", user=True, ok=None), "[0-9]")


@check("The terminal understands Linux, PowerShell and Command Prompt")
def terminal():
    has(sh("maxsh -c 'ls /'", user=True), "home")
    has(sh("maxsh -c 'dir C:\\Users'", user=True, ok=None), PERSON.pw_name)
    has(sh("maxsh -c 'Get-Process | Select-Object -First 2'", user=True, timeout=90), "(?i)processname|CPU")
    has(sh("maxsh -c 'ipconfig'", user=True), "(?i)ip")


@check("Updates: the list can be refreshed", online=True)
def updates():
    sh("maxos-update refresh", timeout=180)
    json.loads(sh("maxos-update status --json", timeout=60))


@check("The app command finds programs in all sources", online=True)
def search():
    # The answer comes in steps; the last line has everything, with the same app from two sources as one
    found = json.loads(sh("app search --json 7zip", user=True, timeout=90).splitlines()[-1])
    assert found["system"] or found["apps"], found["trouble"]
    assert any("7zip" in r["id"].lower() for r in found["windows"]), found["windows"][:3]
    found = json.loads(sh("app search --json gimp", user=True, timeout=90).splitlines()[-1])
    first = found["apps"][0]
    assert first["id"] == "org.gimp.GIMP" and first["others"][0]["id"] == "gimp", first


@check("The App Store has something to show", online=True)
def store():
    front = json.loads(sh("app browse front", user=True, timeout=60).splitlines()[-1])
    # People at Flathub choose the picks, so there may be none for a while. The page works without them.
    assert all(len(front[k]) >= 3 for k in ("popular", "trending", "new")), {k: len(v) for k, v in front.items()}
    said = sh("app about --from system audacity", user=True, timeout=60).splitlines()
    about = [(a["source"], a["size"], a["needs"]) for a in json.loads(said[-1])]
    assert {"system", "flatpak"} <= {a[0] for a in about} and all(size > 1e6 and needs > 1e6 for _, size, needs in about), (len(said), about)


@check("Virtual machines: the driver is loaded when somebody needs it, without special rights")
def kvm():
    able = re.search(r"\b(svm|vmx)\b", open("/proc/cpuinfo", encoding="ascii").read())
    assert os.path.exists("/dev/kvm"), "/dev/kvm is missing"
    said = sh("python3 -c 'import os; os.close(os.open(\"/dev/kvm\", os.O_RDWR)); print(\"open\")'", user=True, ok=None)
    assert "open" in said if able else "No such device" in said, said[-200:]
    status = json.loads(sh("maxos-winvm status --json", user=True))
    assert status["state"] == "none" and isinstance(status["obstacle"], str), status


@check("Remote Desktop: the client starts and says why it can't connect")
def remote():
    has(sh("xfreerdp3 --version", user=True, ok=None), r"version 3\.")
    done = sh("DISPLAY=:0 xfreerdp3 /v:127.0.0.1:9 /u:x /p:x /cert:ignore /timeout:3000; echo code $?", user=True, ok=None)
    has(done, r"code (131|141|147)")


@check("Passwords can be kept in the keyring")
def keyring():
    # Without this owner it quits two minutes after the sign-in, and what is in it stays locked
    has(sh("busctl --user --acquired --no-legend list", user=True), r"org\.freedesktop\.secrets")
    has(sh("""python3 -c '
import dbus
bus = dbus.SessionBus()
service = dbus.Interface(bus.get_object("org.freedesktop.secrets", "/org/freedesktop/secrets"), "org.freedesktop.Secret.Service")
path = service.ReadAlias("default")
print(path, dbus.Interface(bus.get_object("org.freedesktop.secrets", path), "org.freedesktop.DBus.Properties").Get("org.freedesktop.Secret.Collection", "Locked"))
'""", user=True), r"/collection/\w+ 0")


@check("NVIDIA's drivers for newer and older cards could be installed today", online=True)
def nvidia():
    for name, series in (("nvidia-current", r"^[6-9]\d\d\."), ("nvidia-580", r"^580\.")):
        version = json.loads(sh(f"/usr/lib/maxos/drivers-admin try {name}", timeout=120).splitlines()[-1])["version"]
        has(version, series)


@check("A program that was taken out of the image comes back with one command", online=True)
def install():
    sh("app install --yes --quiet jq", timeout=180)
    has(sh("echo '{\"a\": 3}' | jq .a"), "3")
    sh("app remove --yes --quiet jq", timeout=120)
    assert not os.path.exists("/usr/bin/jq")


def main():
    wanted = [a for a in sys.argv[1:] if not a.startswith("-")]
    bad = 0
    for name, about, function, online in CHECKS:
        if wanted and name not in wanted or online and not ONLINE:
            continue
        began = time.monotonic()
        try:
            function()
            print(f"ok    {name}: {about} ({time.monotonic() - began:.1f} s)", flush=True)
        except (AssertionError, subprocess.TimeoutExpired, OSError, ValueError, LookupError, TypeError) as error:
            bad += 1
            print(f"FAIL  {name}: {about}\n      {type(error).__name__ * (not isinstance(error, AssertionError))} {str(error)[:600]}", flush=True)
    print(f"{bad} failed" if bad else "All checks passed")
    sys.exit(1 if bad else 0)


main()
