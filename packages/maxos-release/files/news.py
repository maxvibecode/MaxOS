#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Writes what the package maxos-release contains, from the folder release/ and the lists in image/.

    news.py SOURCE RELEASE VERSION BUILD CODENAME OUTPUT"""
import json
import os
import sys

source, about, version, build, codename, out = sys.argv[1:]


def read(path, otherwise=""):
    try:
        with open(os.path.join(source, path), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return otherwise


def save(name, text):
    with open(os.path.join(out, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def packages(path):
    return [word for line in read(path).splitlines() for word in line.split("#")[0].split()]


os.makedirs(out, exist_ok=True)
major = int(version.split(".")[0])
place = dict(line.split("=", 1) for line in read(about + "/distribution.conf").splitlines() if "=" in line and not line.startswith("#"))
repository = place.get("Repository", "").strip()
address = place.get("Address", "").strip() or (f"https://github.com/{repository}/releases" if repository else "")
news = json.loads(read(about + "/news.json", "{}"))
consists = sorted(set(packages("image/packages.list") + packages("image/maxos-packages.list")))

release = {"version": version, "build": build, "major": major, "debian": codename, "notes": news.get("notes", []), "performance": news.get("performance", [])}
save("release.json", json.dumps(release, ensure_ascii=False, indent=1) + "\n")
save("repository.json", json.dumps({"address": address, "stable": place.get("Stable", "latest/download/").strip(), "testing": place.get("Testing", "download/testing/").strip(), "major": major}, indent=1) + "\n")
save("system-packages", "\n".join(consists) + "\n")
save("os-release", f'''PRETTY_NAME="MaxOS {version}"
NAME="MaxOS"
VERSION="{version}"
VERSION_ID="{version}"
BUILD_ID="{build}"
VERSION_CODENAME={codename}
DEBIAN_CODENAME={codename}
ID=maxos
ID_LIKE=debian
LOGO=maxos
VENDOR_NAME="MaxOS"
''')
# Computers read this from the signed list of packages, before they install anything
told = {**{k: release[k] for k in ("version", "notes", "performance")}, "packages": consists, "hold": json.loads(read(about + "/holds.json", "{}")), "next": json.loads(read(about + "/next.json", "{}"))}
save("control", "MaxOS-News: " + json.dumps(told, ensure_ascii=True, separators=(",", ":")) + "\n")
