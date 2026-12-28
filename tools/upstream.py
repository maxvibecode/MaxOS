#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Looks for new stable versions of everything that MaxOS builds itself (build/sources.list).

    upstream.py [NAME...] [--days N] [--write] [--json]

Debian's packages need none of this: computers get them from Debian. Only finished releases
count, never release candidates, and only after N days (default 5), because a bad release is
usually taken back within a few. --write puts the new address and checksum into the list.

What MaxOS changes in its own way (the window manager) only moves within its series by itself.
A newer series is reported as "ahead": somebody has to carry the changes over."""
import argparse
import email.utils
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LIST = os.path.join(HERE, "../build/sources.list")
WINE_KEY = os.path.join(HERE, "wine-release-key.asc")
NVIDIA = "https://developer.download.nvidia.com/compute/cuda/repos/debian12/x86_64/"
NVIDIA_KEY = os.path.join(HERE, "nvidia-580-key.asc")
NVIDIA_FILES = os.path.join(HERE, "../packages/maxos-hardware/files")


silent = set()  # servers that don't answer today. Tomorrow they are asked again.


def get(address, method="GET", raw=False, patience=25):
    server = address.split("/")[2]
    if server in silent:
        raise OSError(f"{server} does not answer")
    request = urllib.request.Request(address, method=method, headers={"User-Agent": "maxos-upstream"})
    if address.startswith("https://api.github.com/") and os.environ.get("GITHUB_TOKEN"):
        request.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=patience) as answer:
                return answer.headers if method == "HEAD" else answer.read() if raw else answer.read().decode()
        except urllib.error.HTTPError as error:
            if error.code < 500 or attempt == 2:
                raise
        except OSError:
            if attempt == 2:
                silent.add(server)
                raise
        time.sleep(2 ** attempt)
    return None


def numbers(version):
    """12.0-rc3 comes before 12.0, and 0.9 before 0.10"""
    main, _, rc = version.partition("-rc")
    return [int(n) for n in re.findall(r"\d+", main)] + [0] * (6 - len(re.findall(r"\d+", main))) + [int(rc) if rc else 9999]


def debian_numbers(version):
    """1:1.0 is newer than 9.0"""
    epoch, _, rest = version.rpartition(":")
    return [int(epoch or 0), *numbers(rest)]


def age(when):
    return (time.time() - when) / 86400


def iso(text):
    return time.mktime(time.strptime(text[:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone


# Each of these returns [(version, address, time)] of finished releases

def github_files(project, pattern):
    """Files that the project itself attached to its releases"""
    found = []
    for release in json.loads(get(f"https://api.github.com/repos/{project}/releases?per_page=40")):
        if release["draft"] or release["prerelease"]:
            continue
        for asset in release["assets"]:
            if match := re.fullmatch(pattern, asset["name"]):
                version = match[1] if match.groups() else release["tag_name"].lstrip("v")
                found.append((version, asset["browser_download_url"], iso(release["published_at"]), (asset.get("digest") or "").removeprefix("sha256:")))
    return found


def github_tags(project, pattern):
    found = []
    for tag in json.loads(get(f"https://api.github.com/repos/{project}/tags?per_page=60")):
        if match := re.fullmatch(pattern, tag["name"]):
            found.append((match[1], f"https://github.com/{project}/archive/refs/tags/{tag['name']}.tar.gz", lambda sha=tag["commit"]["sha"]: iso(json.loads(get(f"https://api.github.com/repos/{project}/commits/{sha}"))["commit"]["committer"]["date"]), ""))
    return found


def gitlab_tags(host, project, pattern):
    found = []
    for tag in json.loads(get(f"https://{host}/api/v4/projects/{project.replace('/', '%2F')}/repository/tags?per_page=60")):
        if match := re.fullmatch(pattern, tag["name"]):
            name = project.split("/")[1]
            found.append((match[1], f"https://{host}/{project}/-/releases/{tag['name']}/downloads/{name}-{tag['name']}.tar.gz", iso(tag["commit"]["committed_date"]), ""))
    return found


def folder(address, pattern):
    """A plain list of files on a web server"""
    found = {}
    for match in re.finditer(pattern, get(address)):
        found[match[1]] = (match[1], address + match[0], lambda file=match[0]: email.utils.parsedate_to_datetime(get(address + file, "HEAD")["Last-Modified"]).timestamp(), "")
    return list(found.values())


def wine_releases():
    """The stable series N.0 with its repairs N.0.1, N.0.2. The development versions between them are not for everybody."""
    base = "https://dl.winehq.org/wine/source/"
    series = sorted({m for m in re.findall(r'href="(\d+\.0)/"', get(base))}, key=numbers)[-2:]
    return [entry for s in series for entry in folder(f"{base}{s}/", r"wine-(\d+\.0(?:\.\d+)?)\.tar\.xz")]


def powershell_releases():
    """The versions with long support: an even number in the middle"""
    return [r for r in github_files("PowerShell/PowerShell", r"powershell-(7\.\d+\.\d+)-linux-x64\.tar\.gz") if int(r[0].split(".")[1]) % 2 == 0]


SOURCES = {
    # name: (how to look, whether it may only move within its series)
    "wlroots": (lambda: gitlab_tags("gitlab.freedesktop.org", "wlroots/wlroots", r"(\d+\.\d+\.\d+)"), True),
    "scenefx": (lambda: github_tags("wlrfx/scenefx", r"(\d+\.\d+(?:\.\d+)?)"), True),
    "labwc": (lambda: github_tags("labwc/labwc", r"(\d+\.\d+\.\d+)"), True),
    "libdrm": (lambda: folder("https://dri.freedesktop.org/libdrm/", r"libdrm-(2\.4\.\d+)\.tar\.xz(?=\")"), False),
    # Numbers such as 0.47 are for its developers
    "pixman": (lambda: [r for r in folder("https://www.cairographics.org/releases/", r"pixman-(\d+\.\d+\.\d+)\.tar\.xz(?=\")") if int(r[0].split(".")[1]) % 2 == 0], False),
    "portal": (lambda: github_files("emersion/xdg-desktop-portal-wlr", r"xdg-desktop-portal-wlr-(\d+\.\d+\.\d+)\.tar\.gz"), True),
    "adwgtk3": (lambda: github_files("lassekongo83/adw-gtk3", r"adw-gtk3v?(\d+[\d.]*)\.tar\.xz"), False),
    "uosc": (lambda: github_files("tomasklaen/uosc", r"uosc\.zip"), False),
    "wine": (wine_releases, False),
    "dxvk": (lambda: github_files("doitsujin/dxvk", r"dxvk-(\d+\.\d+(?:\.\d+)?)\.tar\.gz"), False),
    "vkd3d": (lambda: github_files("HansKristian-Work/vkd3d-proton", r"vkd3d-proton-(\d+\.\d+(?:\.\d+)?)\.tar\.zst"), False),
    "winetricks": (lambda: github_tags("Winetricks/winetricks", r"(\d{8})"), False),
    "powershell": (powershell_releases, False),
}
FIXED = {"dxvk1": "the last version for older graphics cards", "filewindow": "has to fit to Debian's libfm-qt", "winemono": "Wine decides", "winegecko32": "Wine decides", "winegecko64": "Wine decides"}
SAME = {"0.5": "0.5.0"}


def nvidia_580():
    """NVIDIA's last driver for older cards: its version, its age and the list of its files with their checksums.
    Computers check the files against this list, because apt no longer takes the key of that archive."""
    release, index = get(NVIDIA + "InRelease", raw=True), get(NVIDIA + "Packages.gz", raw=True)
    signed(NVIDIA_KEY, release)
    if f" {hashlib.sha256(index).hexdigest()} {len(index)} Packages.gz" not in re.sub(r" +", " ", release.decode()):
        raise SystemExit("NVIDIA's list of files doesn't fit to its signature. Nothing was changed.")
    there = [dict(line.split(": ", 1) for line in block.split("\n") if ": " in line and line[0] != " ") for block in gzip.decompress(index).decode().split("\n\n") if block.strip()]
    version = max((p["Version"] for p in there if p["Package"] == "nvidia-driver-libs" and p["Version"].startswith("580.")), key=numbers)
    fits = [p for p in there if p["Architecture"] in ("amd64", "all")]
    # The link to Wayland and X has numbers of its own, and the driver needs newer ones than Debian has
    have = {p["Package"]: p for p in sorted(fits, key=lambda p: debian_numbers(p["Version"])) if p["Package"].startswith("libnvidia-egl-")}
    have |= {p["Package"]: p for p in fits if p["Version"].split("-")[0] == version.split("-")[0]}
    with open(NVIDIA_FILES + "/drivers-admin", encoding="utf-8") as f:
        todo = ["nvidia-kernel-dkms", *json.loads(re.search(r"(?m)^PARTS = (\[.*\])$", f.read())[1])]
    files = {}
    while todo:
        name = todo.pop()
        if name in files or name not in have:  # the rest is in Debian
            continue
        files[name] = have[name]
        for group in ", ".join(have[name].get(field, "") for field in ("Depends", "Pre-Depends")).split(","):
            names = [re.split(r"[ (:]", choice.strip())[0] for choice in group.split("|")]
            todo.append(next((n for n in names if n in have), ""))
    lines = [f"{p['SHA256']} {p['Size']} {p['Filename'].removeprefix('./')}" for _, p in sorted(files.items(), key=lambda e: (e[0] != "nvidia-driver-libs", e[0]))]
    when = email.utils.parsedate_to_datetime(get(NVIDIA + lines[0].split()[2], "HEAD")["Last-Modified"]).timestamp()
    return version, when, f"""# NVIDIA's driver 580, the last one for the GeForce 750, 900 and 1000 and the Titan V: checksum, size and
# name of each file. Written by tools/upstream.py, which checks the signature of NVIDIA's archive.
{NVIDIA}
""" + "\n".join(lines) + "\n"


def nvidia_580_now(whole=False):
    with open(NVIDIA_FILES + "/nvidia-580.list", encoding="utf-8") as f:
        text = f.read()
    return text if whole else re.search(r"nvidia-driver-libs_([^_]+)_", text)[1]


def current():
    """What the list says: name -> (address, checksum)"""
    with open(LIST, encoding="utf-8") as f:
        return {w[0]: (w[1], w[2]) for line in f if (w := line.split()) and not line.startswith("#")}


def version_of(address):
    """The version in an address, as build/lib.sh finds it"""
    found = re.findall(r"\d+(?:\.\d+)+(?:-rc\d+)?|\d{8}", address)
    return found[-1] if found else ""


def look(names=(), days=5.0):
    """[{name, old, new, address, digest}] and what is ahead of us"""
    new, ahead, failed = [], [], []
    for name, (address, _) in current().items():
        if name in FIXED or names and name not in names or name not in SOURCES:
            continue
        find, careful = SOURCES[name]
        old = version_of(address)
        try:
            found = sorted((r for r in find() if numbers(r[0]) > numbers(old)), key=lambda r: numbers(r[0]), reverse=True)
            for version, url, when, digest in found:
                if careful and version.split(".")[:2] != old.split(".")[:2]:
                    if not any(a["name"] == name for a in ahead):
                        ahead.append({"name": name, "old": old, "new": version})
                    continue
                if age(when() if callable(when) else when) < days:
                    continue
                new.append({"name": name, "old": old, "new": version, "address": url, "digest": digest})
                break
        except (OSError, ValueError, KeyError, TypeError) as error:
            failed.append({"name": name, "problem": f"{type(error).__name__}: {error}"[:200]})
    if not names or "nvidia580" in names:
        try:
            old = nvidia_580_now()
            version, when, text = nvidia_580()
            if (numbers(version) > numbers(old) or numbers(version) == numbers(old) and text != nvidia_580_now(whole=True)) and age(when) >= days:
                new.append({"name": "nvidia580", "old": old, "new": version, "address": NVIDIA, "digest": "", "list": text})
        except (OSError, ValueError, KeyError, TypeError) as error:
            failed.append({"name": "nvidia580", "problem": f"{type(error).__name__}: {error}"[:200]})
    return new, ahead, failed


def load(address, wanted=""):
    """The file's checksum. Where the project says what it has to be, both must agree."""
    data = get(address, raw=True)
    found = hashlib.sha256(data).hexdigest()
    if wanted and wanted != found:
        raise SystemExit(f"{address}: the project says its checksum is {wanted}, but it is {found}")
    if "dl.winehq.org/wine/source/" in address:
        signed(WINE_KEY, data, get(address + ".sign", raw=True))
    return found, data


def signed(key, data, signature=None):
    """Whether this key signed it. A text can bring its signature along."""
    with tempfile.TemporaryDirectory(prefix="maxos-signed-") as home:
        for name, content in (("data", data), ("sign", signature)):
            if content is not None:
                with open(f"{home}/{name}", "wb") as f:
                    f.write(content)
        env = {**os.environ, "GNUPGHOME": home}
        subprocess.run(["gpg", "--batch", "--quiet", "--import", key], env=env, check=True)
        if subprocess.run(["gpg", "--batch", "--quiet", "--verify", *([home + "/sign"] if signature is not None else []), home + "/data"], env=env, capture_output=True, check=False).returncode:
            raise SystemExit(f"The signature does not fit to {os.path.basename(key)}. Nothing was changed.")


def parts_of_wine(data):
    """Which Mono and Gecko this Wine wants: it asks for exactly these"""
    with tempfile.NamedTemporaryFile(suffix=".tar.xz") as f:
        f.write(data)
        f.flush()
        text = subprocess.run(["tar", "-xOf", f.name, "--wildcards", "*/dlls/appwiz.cpl/addons.c"], capture_output=True, text=True, check=True).stdout
    mono, gecko = (re.search(rf'#define {kind}_VERSION "([\d.]+)"', text)[1] for kind in ("MONO", "GECKO"))
    base = "https://dl.winehq.org/wine"
    return {"winemono": f"{base}/wine-mono/{mono}/wine-mono-{mono}-x86.tar.xz", "winegecko32": f"{base}/wine-gecko/{gecko}/wine-gecko-{gecko}-x86.tar.xz", "winegecko64": f"{base}/wine-gecko/{gecko}/wine-gecko-{gecko}-x86_64.tar.xz"}


def write(updates):
    """Puts them into the list. The order and the comments stay."""
    known = current()
    changes = {}
    for u in updates:
        if u["name"] == "nvidia580":
            with open(NVIDIA_FILES + "/nvidia-580.list", "w", encoding="utf-8", newline="") as f:
                f.write(u["list"])
            continue
        changes[u["name"]], data = (u["address"], load(u["address"], u["digest"])), None
        if u["name"] == "wine":
            data = changes["wine"][1][1]
            for name, address in parts_of_wine(data).items():
                if known[name][0] != address:
                    changes[name] = (address, load(address))
    with open(LIST, encoding="utf-8", newline="") as f:
        lines = f.read().split("\n")
    for i, line in enumerate(lines):
        words = line.split()
        if words and words[0] in changes:
            address, (checksum, _) = changes[words[0]]
            lines[i] = f"{words[0]:<9} {address} {checksum}"
    with open(LIST, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(lines))
    return sorted(changes)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("names", nargs="*")
    p.add_argument("--days", type=float, default=5)
    p.add_argument("--write", action="store_true")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    new, ahead, failed = look(args.names, args.days)
    if args.write and new:
        write(new)
    if args.json:
        print(json.dumps({"new": new, "ahead": ahead, "failed": failed}, indent=1))
        return
    for u in new:
        print(f"{u['name']}  {u['old']} -> {u['new']}")
    for a in ahead:
        print(f"{a['name']}  {a['new']} is another series than {a['old']}: the changes of MaxOS must be carried over by hand")
    for f in failed:
        print(f"{f['name']}  could not be asked: {f['problem']}", file=sys.stderr)
    if not new:
        print("Everything that MaxOS builds itself is current.")


if __name__ == "__main__":
    main()
