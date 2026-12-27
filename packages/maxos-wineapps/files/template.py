#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""template.py ENGINE PREFIX OUT: splits a new Windows folder into what the engine has as well
(only a list of names) and the rest, which every new Windows folder starts with."""
import hashlib
import os
import sys
import tarfile

engine, prefix, out = sys.argv[1:4]


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


known = {}
for root in ("usr/lib/x86_64-linux-gnu/wine/x86_64-windows", "usr/lib/x86_64-linux-gnu/wine/i386-windows", "usr/share/wine/nls", "usr/share/wine/fonts", "usr/share/wine/winmd"):
    for here, _, names in os.walk(f"{engine}/{root}"):
        for name in names:
            path = f"{here}/{name}"
            known.setdefault((os.path.getsize(path), digest(path)), "/" + os.path.relpath(path, engine))
shared, rest = [], 0
for here, _, names in os.walk(prefix + "/drive_c"):
    for name in names:
        path = f"{here}/{name}"
        if os.path.islink(path):
            continue
        source = known.get((os.path.getsize(path), digest(path)))
        if source:
            shared.append(f"{os.path.relpath(path, prefix + '/drive_c')}\t{source}")
            os.unlink(path)
        else:
            rest += os.path.getsize(path)
# The engine ran from the build folder and is going to be in /usr
wrong, right = ("Z:" + engine + "/").replace("/", "\\\\"), "Z:\\\\"
for name in ("system.reg", "user.reg", "userdef.reg"):
    with open(f"{prefix}/{name}", encoding="utf-8") as f:
        text = f.read()
    with open(f"{prefix}/{name}", "w", encoding="utf-8") as f:
        f.write(text.replace(wrong, right))
with open(prefix + "/.update-timestamp", "w", encoding="utf-8") as f:
    f.write("disable\n")  # maxos-wine updates the folder itself, with a word to the person
for name in ("dosdevices",):
    for link in os.listdir(f"{prefix}/{name}"):
        os.unlink(f"{prefix}/{name}/{link}")
    os.rmdir(f"{prefix}/{name}")


def plain(info):
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    return info


os.makedirs(out, exist_ok=True)
with tarfile.open(out + "/template.tar", "w") as t:
    for name in sorted(os.listdir(prefix)):
        t.add(f"{prefix}/{name}", name, filter=plain)
with open(out + "/files", "w", encoding="utf-8") as f:
    f.write("\n".join(sorted(shared)) + "\n")
print(f"{len(shared)} files shared with the engine, {rest >> 20} MB of its own")
