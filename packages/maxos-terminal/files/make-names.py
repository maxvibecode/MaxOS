#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""For the build: which package of Debian has which command, and which Windows commands get a
link in the PATH.   make-names.py PACKAGES.TSV NAMES.TXT"""
import glob
import os
import re
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [here, os.path.join(os.environ.get("SRC", ""), "packages/maxos-apps/files"), os.path.join(here, "../../maxos-apps/files")]

# ---- commands and packages, from the signed lists of Debian
cache = "/var/cache/maxos/contents"
lists = cache + "/lists"
os.makedirs(lists + "/partial", exist_ok=True)
with open(cache + "/apt.conf", "w", encoding="utf-8") as f:
    f.write('''Dir::State::lists "%s";
Acquire::Languages "none";
Acquire::IndexTargets::deb::Contents-deb {
  MetaKey "$(COMPONENT)/Contents-$(ARCHITECTURE)"; ShortDescription "Contents-$(ARCHITECTURE)";
  Description "$(RELEASE)/$(COMPONENT) $(ARCHITECTURE) Contents (deb)"; KeepCompressed "true"; DefaultEnabled "true"; };
''' % lists)
subprocess.run(["apt-get", "-qq", "update"], env={**os.environ, "APT_CONFIG": cache + "/apt.conf"}, check=True)
targets = sorted(glob.glob(lists + "/*_Contents-*"))
found = {}
for path in targets:
    for line in subprocess.Popen(["/usr/lib/apt/apt-helper", "cat-file", path], stdout=subprocess.PIPE, text=True, errors="replace").stdout:
        if "bin/" not in line and "games/" not in line:
            continue
        hit = re.match(r"(?:usr/)?(?:s?bin|games)/([\w.+-]+)\s+(\S+)$", line)
        if hit:
            found.setdefault(hit[1], set()).update(p.rsplit("/", 1)[-1] for p in hit[2].split(","))
if len(found) < 10000:
    sys.exit("the lists of Debian could not be read")


def order(name):
    base = re.sub(r"[-.\d]+$", "", name)
    return lambda p: (p != name, p != base, not name.startswith(p.split("-")[0]), bool(re.search(r"-(dbg|dev|cross|\w+-linux-gnu\w*|mingw\w*)|^(elpa|ruby|golang)-", p)), len(p), p)


with open(sys.argv[1], "w", encoding="utf-8", newline="\n") as f:
    for name in sorted(found, key=str.encode):
        f.write(name + "\t" + ",".join(sorted(found[name], key=order(name))[:3]) + "\n")

# ---- Windows commands that every program can start
from maxcmd import system  # noqa: E402
table = {}
with open(os.path.join(here, "windows.tsv"), encoding="utf-8") as f:
    for line in f:
        parts = line.rstrip("\n").split("\t")
        if len(parts) > 1 and not line.startswith("#"):
            table[parts[0]] = parts[1]
# What only a shell can do (the folder, variables, batch files), and names with another meaning in Bash
inside = {"assoc", "call", "cd", "chdir", "cls", "date", "echo", "endlocal", "exit", "explain", "facts", "ftype", "goto", "path", "popd", "prompt", "pushd", "pwsh", "rem", "set", "setlocal", "shift", "time", "title", "write", "open"}
names = {n for n, k in table.items() if k in ("win", "both", "diff", "open", "no") and re.fullmatch(r"[a-z][\w.-]*", n) and "-" not in n[3:]} | set(system.TOOLS)
names = {n for n in names if n not in inside and not n.endswith("+") and table.get(n) != "posh" and n not in ("yum", "dnf", "pacman", "yay", "zypper", "snap", "brew", "rpm", "convert")}
with open(sys.argv[2], "w", encoding="utf-8", newline="\n") as f:
    f.write("".join(n + "\n" for n in sorted(names)))
print(len(found), "commands of Debian,", len(names), "Windows commands")
