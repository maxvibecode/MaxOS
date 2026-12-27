# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs apt-get for the MaxOS tools: tells the progress as JSON lines, keeps a log and
explains the usual problems in plain words. Used by app-admin, drivers-admin and maxos-update."""
import contextlib
import fcntl
import os
import re
import subprocess
import time

from maxos_system import STATE, fail, progress, read, write

LOG = STATE + "/apps.log"
ENVIRONMENT = {**os.environ, "DEBIAN_FRONTEND": "noninteractive", "LC_ALL": "C.UTF-8", "PATH": "/usr/sbin:/usr/bin:/sbin:/bin"}
UNFINISHED = "/var/lib/dpkg/updates"
LISTS = "/var/lib/apt/lists"


def turn():
    """Waits until nobody else loads the lists, for up to two minutes. apt itself would give up at once.
    Says whether somebody did."""
    others = False
    with open(LISTS + "/lock", "a", encoding="ascii") as lock:
        for _ in range(400):
            try:
                fcntl.lockf(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                others = True
                time.sleep(0.3)
    return others


@contextlib.contextmanager
def loading():
    """Around "apt-get update". apt never makes sure that its lists are on the disk, so a power cut soon
    after leaves empty files. It takes those for good until a server has a new list, which can be weeks."""
    turn()
    begin = time.time() - 1
    for entry in os.scandir(LISTS):
        if entry.is_file() and entry.name != "lock" and not entry.stat().st_size:
            os.remove(entry.path)
    yield
    for path in [entry.path for entry in os.scandir(LISTS) if entry.is_file() and entry.stat().st_ctime >= begin] + [LISTS]:
        file = os.open(path, os.O_RDONLY)
        os.fsync(file)
        os.close(file)


def follow(words, tell):
    """Runs apt-get and calls tell(kind, part, what) while it works. Gives back its exit code and what it wrote."""
    command = ["apt-get", "-y", "-q", "--no-install-recommends", "-o", "APT::Status-Fd=3", "-o", "Dpkg::Options::=--force-confdef", "-o", "Dpkg::Options::=--force-confold", "-o", "DPkg::Lock::Timeout=120", *words]
    reader, writer = os.pipe()
    os.makedirs(STATE, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as log:
        log.write(f"\n== {time.strftime('%Y-%m-%d %H:%M:%S')}  {' '.join(words)}\n")
        log.flush()
        begin = os.path.getsize(LOG)
        process = subprocess.Popen(["sh", "-c", f'exec 3>&{writer}; exec "$@"', "sh", *command], stdin=subprocess.DEVNULL, stdout=log, stderr=log, env=ENVIRONMENT, pass_fds=[writer])
        os.close(writer)
        with os.fdopen(reader, encoding="utf-8", errors="replace") as lines:
            for line in lines:
                kind, _, rest = line.partition(":")
                fields = rest.split(":", 2)
                if len(fields) < 3 or kind not in ("dlstatus", "pmstatus"):
                    continue
                try:
                    part = float(fields[1]) / 100
                except ValueError:
                    continue
                tell(kind, part, fields[0] + " " + fields[2])
        code = process.wait()
    return code, read(LOG)[begin:]


def update(tell=lambda *_: None):
    """Loads the lists of packages. Any server that can't be reached is a failure here."""
    with loading():
        return follow(["-o", "APT::Update::Error-Mode=any", "update"], tell)


def mend():
    """After a power cut in the middle of an installation dpkg refuses everything until that is
    finished. This does it, so that nobody needs a terminal. Says whether there was anything."""
    try:
        with open("/var/lib/dpkg/lock-frontend", "w", encoding="ascii") as lock:
            fcntl.lockf(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False  # somebody installs something at this moment
    if not os.listdir(UNFINISHED) and not subprocess.run(["dpkg", "--audit"], capture_output=True, env=ENVIRONMENT, check=False).stdout.strip():
        return False
    os.makedirs(STATE, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as log:
        log.write(f"\n== {time.strftime('%Y-%m-%d %H:%M:%S')}  finishing an interrupted installation\n")
        log.flush()

        def dpkg(*words):
            return subprocess.run(["dpkg", "--force-confdef", "--force-confold", *words], stdin=subprocess.DEVNULL, stdout=log, stderr=log, env=ENVIRONMENT, check=False).returncode
        def fixed():
            return not follow(["--fix-broken", "install"], lambda *_: None)[0]
        dpkg("--configure", "-a")
        # The lists may be lost as well. Without them nobody knows what the servers have, so then it waits for the internet.
        if not fixed() and not update()[0] and not fixed():
            # Half unpacked, and no server has it: a package that somebody installed from a file
            states = subprocess.run(["dpkg-query", "-W", "-f", "${Package}:${Architecture} ${db:Status-Eflag}\n"], capture_output=True, text=True, env=ENVIRONMENT, check=False).stdout
            for name in [line.split()[0].removesuffix(":all") for line in states.splitlines() if line.endswith(" reinstreq")]:
                dpkg("--force-remove-reinstreq", "--remove", name)
            fixed()
    return True


def apt(words, title, start=0.0, end=1.0):
    mend()
    half = 0.5 if words[0] != "remove" else 0
    code, said = follow(words, lambda kind, part, _: progress(start + (end - start) * (part * half if kind == "dlstatus" else half + part * (1 - half)), "Downloading" if kind == "dlstatus" else title))
    if code:
        tail = [line for line in said.splitlines() if line.startswith("E: ")]
        text = " ".join(tail)
        if re.search("resolv|connect|Temporary failure|timed out|unreachable", text):
            fail("The internet can't be reached. Check the connection and try again.")
        if "held broken packages" in text or "Unmet dependencies" in text or "unmet" in text:
            fail("This app needs parts that don't fit to this version of MaxOS. The Flatpak version may work:  app install NAME --from flathub")
        fail(tail[-1].removeprefix("E: ") if tail else "That did not work. The details are in " + LOG)


def fresh():
    """Loads the lists of packages when they are missing or older than a day."""
    stamp = STATE + "/checked"
    try:
        if time.time() - os.path.getmtime(stamp) < 86400 and any(n.endswith("_Packages") or "_Packages" in n for n in os.listdir("/var/lib/apt/lists")):
            return 0.0
    except OSError:
        pass
    refresh(0.3)
    return 0.3


def refresh(end=1.0):
    progress(0, "Loading the list of apps")
    if turn() and any("_Packages" in name for name in os.listdir(LISTS)):
        return  # it has just been loaded, for example for the search in the store
    furthest = 0.0

    def tell(kind, part, _):
        nonlocal furthest
        if part > furthest:  # apt learns the sizes one after the other and would jump back
            furthest = part
            progress(part * end, "Loading the list of apps")
    code, said = update(tell)
    failed = [line for line in said.splitlines() if line.startswith(("E:", "W: Failed", "Err:"))]
    if code or failed:
        fail("The internet can't be reached. Check the connection and try again." if any(re.search("resolv|connect|Temporary|timed out|unreachable", s) for s in failed) else (failed or ["The list of apps can't be loaded."])[0])
    write(STATE + "/checked", "")
