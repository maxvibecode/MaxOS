# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs inside MaxOS: what the system does and needs while nobody uses it.

    idle_guest.py FREE MEMINFO OUTPUT [SECONDS]

FREE and MEMINFO hold what `free -m` and /proc/meminfo said before this program started, so its
own memory doesn't count. Writes JSON to OUTPUT when it is done; nobody has to ask in between,
because asking wakes the system up.
"""
import glob
import json
import os
import re
import subprocess
import sys
import time

SECONDS = float(sys.argv[4]) if len(sys.argv) > 4 else 60


def read(path):
    try:
        with open(path, errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def said(*words, **more):
    return subprocess.run(words, capture_output=True, text=True, check=False, **more).stdout


def name_of(pid):
    line = read(f"/proc/{pid}/cmdline").split("\0")
    if not line[0]:
        return "[" + read(f"/proc/{pid}/comm").strip() + "]"
    name = os.path.basename(line[0].split(" ")[0])
    if re.match(r"^(python3?|sh|bash|perl)[\d.]*$", name):
        name += " " + os.path.basename(next((w for w in line[1:] if w and not w.startswith("-")), ""))
    if name == "maxos-desktop":
        name = os.path.basename(read(f"/proc/{pid}/comm").strip())
    return name


def snapshot():
    now = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        ran = runs = 0
        for path in glob.glob(f"/proc/{pid}/task/*/schedstat"):
            words = read(path).split()
            if len(words) == 3:
                ran += int(words[0])
                runs += int(words[2])
        wrote = re.search(r"^write_bytes: (\d+)", read(f"/proc/{pid}/io"), re.M)
        now[pid] = (ran, runs, int(wrote[1]) if wrote else 0)
    stat = read("/proc/stat")
    cpu = [int(n) for n in stat.split("\n")[0].split()[1:9]]
    disk = [0, 0]
    for line in read("/proc/diskstats").split("\n"):
        words = line.split()
        if len(words) > 10 and re.match(r"^(vd[a-z]|sd[a-z]|nvme\d+n\d+)$", words[2]):
            disk[0] += int(words[7])
            disk[1] += int(words[9])
    return {"time": time.monotonic(), "cpu": cpu, "switches": int(re.search(r"^ctxt (\d+)", stat, re.M)[1]), "interrupts": int(re.search(r"^intr (\d+)", stat, re.M)[1]), "disk": disk, "tasks": now}


def memory():
    words = {line.split()[0].rstrip(":"): [int(n) for n in line.split()[1:]] for line in read(sys.argv[1]).split("\n")[1:] if line}
    info = dict(re.findall(r"^(\w+(?:\(\w+\))?):\s+(\d+)", read(sys.argv[2]), re.M))
    return {"used": words["Mem"][1], "available": words["Mem"][5], "cache": words["Mem"][4], "shared": words["Mem"][3], "swap": words["Swap"][1] if "Swap" in words else 0,
            "total": words["Mem"][0], "programs": int(info["AnonPages"]) // 1024, "kernel": (int(info["SUnreclaim"]) + int(info["KernelStack"]) + int(info["PageTables"]) + int(info.get("Percpu", 0))) // 1024}


def processes():
    found, threads, kernel = [], 0, 0
    for pid in filter(str.isdigit, os.listdir("/proc")):
        if not os.path.exists(f"/proc/{pid}/cmdline"):
            continue
        status = read(f"/proc/{pid}/status")
        if re.search(r"^State:\s+Z", status, re.M):
            continue  # has already ended
        parent = re.search(r"^PPid:\s+(\d+)", status, re.M)
        if pid == "2" or parent and parent[1] == "2":
            kernel += 1
            continue
        rollup = read(f"/proc/{pid}/smaps_rollup")
        size = re.search(r"^Pss:\s+(\d+)", rollup, re.M)
        own = re.search(r"^Pss_Anon:\s+(\d+)", rollup, re.M)
        threads += len(os.listdir(f"/proc/{pid}/task")) if os.path.isdir(f"/proc/{pid}/task") else 0
        found.append({"name": name_of(pid), "pid": int(pid), "mb": round(int(size[1]) / 1024, 1) if size else 0, "own": round(int(own[1]) / 1024, 1) if own else 0})
    return sorted(found, key=lambda p: -p["mb"]), threads, kernel


def units(*more, env=None):
    running = [line.split()[0] for line in said("systemctl", *more, "list-units", "--type=service", "--state=running", "--plain", "--no-legend", env=env).split("\n") if line.strip()]
    timers = [w for line in said("systemctl", *more, "list-timers", "--all", "--plain", "--no-legend", env=env).split("\n") for w in line.split() if w.endswith(".timer")]
    return running, timers


me = os.getpid()
result = {"memory": memory()}
result["programs"], result["threads"], result["kernel threads"] = processes()
result["programs"] = [p for p in result["programs"] if p["pid"] != me and "idle_guest" not in p["name"]]
result["processes"] = len(result["programs"])
person = next((u for u in os.listdir("/run/user") if int(u) >= 1000), "1000") if os.path.isdir("/run/user") else "1000"
result["services"], result["timers"] = units()
who = said("id", "-nu", person).strip()
result["user services"], result["user timers"] = units("--user", "-M", who + "@")
result["packages"] = len(said("dpkg-query", "-W", "-f", "${db:Status-Abbrev}\n").split("ii ")) - 1
result["installed size"] = sum(int(n) for n in said("dpkg-query", "-W", "-f", "${Installed-Size}\n").split() if n.isdigit()) // 1024
# The swap file is room for memory, not part of the system
result["swap file"] = sum(os.stat(f).st_blocks * 512 for f in glob.glob("/swap/*")) // 1048576
result["disk used"] = round(os.statvfs("/").f_frsize * (os.statvfs("/").f_blocks - os.statvfs("/").f_bfree) / 1048576) - result["swap file"]
result["files"] = os.statvfs("/").f_files or int(said("sh", "-c", "find / -xdev | wc -l").strip() or 0)
result["start"] = said("systemd-analyze").split("\n")[0]
one = snapshot()
time.sleep(SECONDS)
two = snapshot()
took = two["time"] - one["time"]
total = sum(two["cpu"]) - sum(one["cpu"])
idle = two["cpu"][3] + two["cpu"][4] - one["cpu"][3] - one["cpu"][4]
result["cpu"] = {"busy percent": round(100 * (total - idle) / max(total, 1), 3), "switches per second": round((two["switches"] - one["switches"]) / took, 1), "interrupts per second": round((two["interrupts"] - one["interrupts"]) / took, 1)}
result["disk"] = {"writes per minute": round((two["disk"][0] - one["disk"][0]) * 60 / took, 1), "written KB per minute": round((two["disk"][1] - one["disk"][1]) / 2 * 60 / took, 1)}
active = []
for pid, (ran, runs, wrote) in two["tasks"].items():
    before = one["tasks"].get(pid, (0, 0, 0))
    if int(pid) != me and (ran > before[0] or wrote > before[2]):
        active.append({"name": name_of(pid), "ms per minute": round((ran - before[0]) / 1e6 * 60 / took, 1), "runs per minute": round((runs - before[1]) * 60 / took), "KB per minute": round((wrote - before[2]) / 1024 * 60 / took, 1)})
result["active"] = sorted(active, key=lambda a: -a["ms per minute"])[:40]
result["program time"] = round(sum(a["ms per minute"] for a in active), 1)
with open(sys.argv[3] + ".new", "w", encoding="utf-8") as f:
    json.dump(result, f)
os.rename(sys.argv[3] + ".new", sys.argv[3])
