# SPDX-License-Identifier: GPL-3.0-or-later
"""Windows programs on MaxOS: their folder, their registry, their entries in the Start menu.

Every person has one Windows folder, ~/.local/share/maxos/windows/main. It is made from a
template in a moment and shares the files of the engine, so it needs 20 MB instead of 340."""
import base64
import fcntl
import glob
import hashlib
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tarfile
import time

sys.path.insert(0, "/usr/lib/maxos")
import maxos_paths as paths  # noqa: E402
import maxos_pe as pe  # noqa: E402

HOME = paths.HOME
DATA = os.environ.get("XDG_DATA_HOME") or HOME + "/.local/share"
CONFIG = os.environ.get("XDG_CONFIG_HOME") or HOME + "/.config"
CACHE = (os.environ.get("XDG_CACHE_HOME") or HOME + "/.cache") + "/maxos"
SHARE = os.environ.get("MAXOS_WINDOWS_SHARE") or "/usr/share/maxos/windows"
DIRECT3D = "/usr/share/maxos/direct3d"
PREFIX, DRIVE, USER = paths.PREFIX, paths.DRIVE, paths.USER
STATE = PREFIX + "/maxos.json"
MENU = DATA + "/applications"
ICONS = DATA + "/maxos/windows/icons"
UNINSTALL = "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\"
FICLONE = 0x40049409


class Problem(Exception):
    """Something to tell the person."""


def load(path, otherwise):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return otherwise


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(path + ".new", path)


def write(path, text):
    """Writes a file only when it changes. Says whether it did."""
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return False
    except (OSError, UnicodeDecodeError):
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(path + ".new", path)
    return True


def setting(name, otherwise):
    settings = load(CONFIG + "/maxos/settings.json", {})
    group, _, key = name.partition(".")
    inside = settings.get(group)
    return inside.get(key, otherwise) if isinstance(inside, dict) else settings.get(name, otherwise)


# ---------------------------------------------------------------- the Windows folder

def stamp():
    """Changes with every version of the engine."""
    try:
        with open(SHARE + "/stamp", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        raise Problem("The support for Windows programs is not installed. Get it with:  app install maxos-wineapps") from None


def share(source, target):
    """Puts a file of the engine into the Windows folder without using space: the file system
    shares the data (Btrfs, XFS). Where it can't, a link does the job."""
    if os.path.lexists(target):
        os.unlink(target)
    if not os.path.isdir("/run/live"):
        try:
            with open(source, "rb") as s, open(target, "wb") as t:
                fcntl.ioctl(t.fileno(), FICLONE, s.fileno())
            return
        except OSError:
            os.unlink(target)
    os.symlink(source, target)


def engine_files():
    """What a Windows folder has in common with the engine: (path below drive_c, file)."""
    with open(SHARE + "/files", encoding="utf-8") as f:
        for line in f:
            inside, _, source = line.rstrip("\n").partition("\t")
            yield inside, source


def make():
    """A new Windows folder."""
    os.makedirs(os.path.dirname(PREFIX), exist_ok=True)
    new = f"{PREFIX}.{os.getpid()}"
    shutil.rmtree(new, ignore_errors=True)
    os.makedirs(new)
    with tarfile.open(SHARE + "/template.tar") as t:
        t.extractall(new, filter="tar")
    os.rename(new + "/drive_c/users/maxosperson", f"{new}/drive_c/users/{USER}")
    for name in ("system.reg", "user.reg", "userdef.reg"):
        with open(f"{new}/{name}", encoding="utf-8") as f:
            text = f.read()
        with open(f"{new}/{name}", "w", encoding="utf-8") as f:
            f.write(text.replace("maxosperson", USER))
    for inside, source in engine_files():
        share(source, f"{new}/drive_c/{inside}")
    os.makedirs(new + "/dosdevices", exist_ok=True)
    for name, target in (("c:", "../drive_c"), ("z:", "/")):
        os.symlink(target, f"{new}/dosdevices/{name}")
    if os.path.isdir(PREFIX):  # somebody else was faster
        shutil.rmtree(new)
        return
    os.rename(new, PREFIX)
    save(STATE, {"stamp": stamp(), "apps": {}})


def personal_folders():
    """Documents, Downloads and so on are the same folders for Windows programs."""
    profile = f"{DRIVE}/users/{USER}"
    for name, known in (("Desktop", "DESKTOP"), ("Documents", "DOCUMENTS"), ("Downloads", "DOWNLOAD"), ("Music", "MUSIC"), ("Pictures", "PICTURES"), ("Videos", "VIDEOS")):
        link, target = f"{profile}/{name}", paths.folder(known)
        if os.path.islink(link):
            if os.readlink(link) == target:
                continue
            os.unlink(link)
        elif os.path.isdir(link):
            try:
                for inside in os.listdir(link):
                    if inside.lower() in ("my music", "my pictures", "my videos", "desktop.ini") or os.path.isdir(f"{link}/{inside}") and not os.listdir(f"{link}/{inside}"):
                        (os.unlink if os.path.islink(f"{link}/{inside}") or os.path.isfile(f"{link}/{inside}") else os.rmdir)(f"{link}/{inside}")
                os.rmdir(link)
            except OSError:
                continue  # a program put something there: keep it
        if not os.path.isdir(target):
            if os.path.realpath(target) == os.path.realpath(HOME):
                continue
            os.makedirs(target, exist_ok=True)
        os.symlink(target, link)


def drives():
    """USB drives and other disks get letters, as on Windows."""
    folder = PREFIX + "/dosdevices"
    wanted = {letter.lower() + ":": path for letter, path in paths.drives().items() if letter < "Z"}
    for name in os.listdir(folder):
        path = f"{folder}/{name}"
        if re.match(r"^[d-y]:$", name) and os.path.islink(path) and os.readlink(path) != wanted.get(name) and os.readlink(path).startswith(("/media/", "/run/media/", "/mnt/")):
            os.unlink(path)
    for name, target in wanted.items():
        if not os.path.lexists(f"{folder}/{name}"):
            os.symlink(target, f"{folder}/{name}")


def direct3d_mode():
    """How Direct3D reaches the graphics card of this computer. Asking takes a moment, so the
    answer is kept until the hardware or the choice in Settings changes."""
    cache = CACHE + "/direct3d.json"
    known = load(cache, None)
    here = [os.path.getmtime(p) if os.path.exists(p) else 0 for p in ("/run/maxos/hardware", CONFIG + "/maxos/settings.json", "/usr/lib/maxos/maxos-vulkan")]
    if known and known.get("for") == here:
        return known["mode"]
    try:
        import maxos_machine as machine
        card = machine.game_card(machine.facts(), setting("games.card", "auto"))
        mode = machine.direct3d(card)
        wish = setting("windowsapps.graphics", "auto")
        if wish == "opengl":
            mode = {"11": "opengl", "12": "vkd3d" if (card or {}).get("vulkan") else "none"}
        elif wish == "vulkan" and mode["11"] == "opengl" and (card or {}).get("vulkan"):
            mode = {"11": "dxvk1", "12": "none"}  # the person wants to try it, although the driver lacks something
    except (ImportError, OSError, ValueError, KeyError):
        mode = {"11": "opengl", "12": "none"}
    save(cache, {"for": here, "mode": mode})
    return mode


def set_direct3d(mode, state):
    """Switches between DXVK/VKD3D-Proton (Vulkan) and Wine's own Direct3D (OpenGL)."""
    wanted = f"{mode['11']} {mode['12']} {stamp()}"
    if state.get("direct3d") == wanted:
        return False
    own = {inside: source for inside, source in engine_files() if re.match(r"windows/(system32|syswow64)/(d3d8|d3d9|d3d10core|d3d11|dxgi|d3d12|d3d12core)\.dll$", inside)}
    source11 = {"dxvk": DIRECT3D, "dxvk1": DIRECT3D + "/older"}.get(mode["11"])
    source12 = DIRECT3D if mode["12"] == "vkd3d-proton" else None
    for folder, bits in (("system32", "x64"), ("syswow64", "x32")):
        for name in ("d3d8", "d3d9", "d3d10core", "d3d11", "dxgi", "d3d12", "d3d12core"):
            target, inside = f"{DRIVE}/windows/{folder}/{name}.dll", f"windows/{folder}/{name}.dll"
            source = source12 if name.startswith("d3d12") else source11
            better = f"{source}/{bits}/{name}.dll" if source else ""
            if better and os.path.exists(better):
                share(better, target)
            elif inside in own:
                share(own[inside], target)
            elif os.path.lexists(target):
                os.unlink(target)  # from DXVK, and Wine has none
    state["direct3d"] = wanted
    return True


def follow_look(state):
    """Hands the accent color and dark mode of MaxOS to the Windows programs that start from now on."""
    path = CONFIG + "/maxos/windows.reg"  # written by the desktop whenever the theme changes
    text = read(path)
    mark = hashlib.sha1(text.encode()).hexdigest()[:12]
    if text and state.get("look") != mark and wine("reg", "import", inside(path)).returncode == 0:
        state["look"] = mark
    titles = "Y" if setting("windowsapps.glassTitles", True) else "N"  # N: Wine draws title bars like those of old Windows
    if state.get("titles", "Y") != titles and wine("reg", "add", "HKCU\\Software\\Wine\\X11 Driver", "/v", "Decorated", "/d", titles, "/f").returncode == 0:
        state["titles"] = titles


class Lock:
    """Two programs started at the same moment don't make the Windows folder twice."""

    def __enter__(self):
        os.makedirs(os.path.dirname(PREFIX), exist_ok=True)
        self.file = open(os.path.dirname(PREFIX) + "/.lock", "w", encoding="utf-8")
        fcntl.flock(self.file, fcntl.LOCK_EX)

    def __exit__(self, *_):
        self.file.close()


def ready(tell=lambda text: None):
    """Makes sure the Windows folder exists, fits the engine and knows the graphics card."""
    with Lock():
        if not os.path.isfile(PREFIX + "/system.reg"):
            if os.path.isdir(PREFIX) and os.listdir(PREFIX):
                os.rename(PREFIX, f"{PREFIX}.broken-{int(time.time())}")
            elif os.path.isdir(PREFIX):
                os.rmdir(PREFIX)
            tell("Getting ready for Windows programs")
            make()
        state = load(STATE, {"stamp": "", "apps": {}})
        before = json.dumps(state)
        personal_folders()
        drives()
        if state.get("stamp") != stamp():
            tell("Updating the support for Windows programs")
            wine("wineboot", "-u", env={"DISPLAY": "", "WAYLAND_DISPLAY": ""}, timeout=300)
            wait_for_server()
            for inside, source in engine_files():
                target = f"{DRIVE}/{inside}"
                if os.path.isdir(os.path.dirname(target)) and (os.path.islink(target) or not os.path.exists(target) or os.path.getsize(target) == os.path.getsize(source)):
                    share(source, target)
            wine("reg", "import", inside(SHARE + "/programs.reg"))
            state["stamp"] = stamp()
            state.pop("direct3d", None)
        set_direct3d(direct3d_mode(), state)
        follow_look(state)
        if json.dumps(state) != before:
            save(STATE, state)


# ---------------------------------------------------------------- running

def environment(extra=None):
    env = dict(os.environ)
    env.update({"WINEPREFIX": PREFIX, "WINEDEBUG": env.get("WINEDEBUG", "-all"), "WINEDLLPATH": env.get("WINEDLLPATH", ""), "DXVK_LOG_LEVEL": "none", "DXVK_LOG_PATH": "none",
                "VKD3D_DEBUG": "none", "VKD3D_SHADER_DEBUG": "none", "VKD3D_SHADER_CACHE_PATH": CACHE + "/shaders", "DXVK_STATE_CACHE_PATH": CACHE + "/shaders", "STAGING_SHARED_MEMORY": "1"})
    for name in ("WINEDLLPATH", "STAGING_SHARED_MEMORY"):
        if not env[name] or name == "STAGING_SHARED_MEMORY":
            del env[name]
    for name in ("QT_QUICK_BACKEND", "MALLOC_ARENA_MAX", "GTK_MODULES"):
        env.pop(name, None)
    env.update(extra or {})
    os.makedirs(CACHE + "/shaders", exist_ok=True)
    return env


ENGINE = os.environ.get("MAXOS_WINE") or "/usr/bin/wine"
SERVER = os.path.join(os.path.dirname(ENGINE), "wineserver")


def wine(*words, env=None, timeout=60, text=True):
    """Runs one of Wine's own tools and gives back what it said. It talks into memory: the services
    that start with the first program would keep a pipe open for seconds after the tool has ended."""
    with open(os.memfd_create("out"), "w+b") as out, open(os.memfd_create("err"), "w+b") as err:
        try:
            done = subprocess.run([ENGINE, *words], env=environment(env), stdin=subprocess.DEVNULL, stdout=out, stderr=err, timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            raise Problem("The Windows part of MaxOS doesn't answer. Close all Windows programs with:  maxos-wine stop") from None
        said = []
        for file in (out, err):
            file.seek(0)
            data = file.read()
            said.append(data.decode(errors="replace").replace("\r\n", "\n") if text else data)
    done.stdout, done.stderr = said
    return done


def server_runs():
    try:
        info = os.stat(PREFIX)
        path = f"/tmp/.wine-{os.getuid()}/server-{info.st_dev:x}-{info.st_ino:x}/socket"
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(0.5)
            s.connect(path)
        return True
    except OSError:
        return False


def wait_for_server(seconds=30):
    try:
        subprocess.run([SERVER, "-w"], env=environment(), timeout=seconds, check=False)
        return True
    except subprocess.TimeoutExpired:
        return False


def processes():
    """Windows programs that are running: {pid: (program, command line)}."""
    found = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{pid}/environ", "rb") as f:
                if f"WINEPREFIX={PREFIX}\0".encode() not in f.read() + b"\0":
                    continue
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                line = f.read().rstrip(b"\0").decode(errors="replace").split("\0")
        except OSError:
            continue
        if line and re.match(r"(?i)^[a-z]:\\|.*\.exe$", line[0]):
            found[int(pid)] = (line[0].replace("/", "\\").rpartition("\\")[2].lower(), line)
    return found


SYSTEM = {"services.exe", "winedevice.exe", "plugplay.exe", "explorer.exe", "rpcss.exe", "svchost.exe", "tabtip.exe", "conhost.exe", "start.exe", "wineboot.exe", "winedbg.exe", "lsass.exe",
          "spoolsv.exe", "wudfhost.exe", "winemenubuilder.exe", "presentationfontcache.exe"}


# ---------------------------------------------------------------- the registry

def unescape(text):
    return re.sub(r"\\(x[0-9a-fA-F]{1,4}|[0-7]{1,3}|.)", lambda m: chr(int(m[1][1:], 16)) if m[1][0] == "x" and len(m[1]) > 1 else
                  chr(int(m[1], 8)) if m[1][0].isdigit() else {"n": "\n", "r": "\r", "t": "\t", "0": "\0"}.get(m[1], m[1]), text)


def value(text):
    text = text.strip()
    if text.startswith('"'):
        return unescape(text[1:text.rindex('"')])
    if text.startswith("dword:"):
        return int(text[6:], 16)
    m = re.match(r'str\(\d+\):"(.*)"$', text, re.S)
    if m:
        return unescape(m[1])
    m = re.match(r"hex\((?:1|2|7)\):(.*)$", text, re.S)
    if m:
        return bytes(int(b, 16) for b in re.findall(r"[0-9a-fA-F]{2}", m[1])).decode("utf-16-le", "replace").rstrip("\0")
    return text


class Registry:
    """Reads what Wine saved. system.reg has 80,000 lines, so only the wanted keys are looked at."""

    def __init__(self):
        self.text = {}
        for name in ("system", "user"):
            try:
                with open(f"{PREFIX}/{name}.reg", encoding="utf-8", errors="replace") as f:
                    self.text[name] = f.read()
            except OSError:
                self.text[name] = ""

    def keys(self, where, start):
        """{key: {name: value}} of every key that begins with a path."""
        text = self.text[where]
        head = "\n[" + start.replace("\\", "\\\\")
        found, low = {}, None
        at = text.find(head)
        if at < 0:  # programs write names in any case
            low = text.lower()
            at = low.find(head.lower())
        while at >= 0:
            end = text.find("\n[", at + 1)
            block = text[at + 1:end if end >= 0 else len(text)]
            name = unescape(re.match(r"\[(.*?)\](?: \d+)?\s*(?:\n|$)", block)[1]) if re.match(r"\[(.*?)\](?: \d+)?\s*(?:\n|$)", block) else ""
            values = {}
            for m in re.finditer(r'^(@|"(?:[^"\\]|\\.)*")=((?:"(?:[^"\\]|\\.)*"|(?:[^\n]*\\\n)*[^\n]*))', block, re.M):
                values["" if m[1] == "@" else unescape(m[1][1:-1])] = value(m[2].replace("\\\n", ""))
            if name:
                found[name] = values
            at = (low or text).find(head.lower() if low else head, at + 1)
        return found


def fresh(types=True):
    """What the registry says now. Wine writes it to the disk every 30 seconds and when it ends, so a
    program that was installed a moment ago isn't there yet. types: also which files programs open."""
    if not server_runs():
        return Registry()
    here = Registry()
    keys = [("system", "HKLM", UNINSTALL[:-1]), ("system", "HKLM", UNINSTALL[:-1].replace("Software\\", "Software\\Wow6432Node\\")), ("user", "HKCU", UNINSTALL[:-1])]
    if types:
        keys += [("system", "HKLM", "Software\\Classes"), ("user", "HKCU", "Software\\Classes")]
    folder = f"{DRIVE}/windows/temp"
    os.makedirs(folder, exist_ok=True)
    names = [f"{folder}/maxos-{os.getpid()}-{i}.reg" for i in range(len(keys))]
    script = f"{folder}/maxos-{os.getpid()}.bat"  # one start of Wine for all keys
    with open(script, "w", encoding="utf-8") as f:
        f.write("@echo off\r\n" + "".join(f'reg export "{root}\\{key}" "{inside(name)}" /y >nul 2>&1\r\n' for (_, root, key), name in zip(keys, names)))
    wine("cmd", "/d", "/c", inside(script))
    os.unlink(script)
    for where in ("system", "user"):  # replace what the files say about installed programs
        here.text[where] = re.sub(r"(?ms)^\[Software\\\\(?:Wow6432Node\\\\)?Microsoft\\\\Windows\\\\CurrentVersion\\\\Uninstall\\\\.*?(?=^\[|\Z)", "", here.text[where])
    for (where, root, _), name in zip(keys, names):
        try:
            with open(name, encoding="utf-16", errors="replace") as f:
                text = f.read().replace("\r\n", "\n")
            os.unlink(name)
        except OSError:
            continue
        long = {"HKLM": "HKEY_LOCAL_MACHINE", "HKCU": "HKEY_CURRENT_USER"}[root]
        here.text[where] += "\n" + re.sub(r"(?m)^\[" + long + r"\\(.*)\]$", lambda m: "[" + m[1].replace("\\", "\\\\") + "]", text)
    return here


# ---------------------------------------------------------------- installed programs

def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("++", "-plus-plus")).strip("-") or "program"


def unix(path):
    """The file behind a Windows path as programs write it into the registry."""
    path = os.path.expandvars(re.sub(r"%([\w()]+)%", lambda m: paths.variables().get(m[1].lower(), m[0]), path.strip().strip('"')))
    if re.match(r"(?i)^c:[\\/]users[\\/]" + re.escape(USER) + r"([\\/]|$)", path):
        return paths.match_case(DRIVE + path[2:].replace("\\", "/"))
    return paths.to_unix(path) if re.match(r"^[A-Za-z]:", path) else path


def inside(path):
    """The name by which Windows programs reach a file. C:\\Users\\NAME only leads to the usual folders of
    a person, like Documents. Everything else in the home folder is reached through Z:."""
    name = paths.to_windows(path)
    try:
        if os.path.samefile(unix(name), path):
            return name
    except OSError:
        pass
    return "Z:" + os.path.abspath(path).replace("/", "\\")


def tidy(name):
    """The name without what installers add: "Notepad++ (64-bit x64)", "GIMP 3.2.8", "PuTTY release 0.85 (64-bit)",
    "7-Zip 26.06 (x64 edition) Package", "IrfanView 64 4.76"."""
    whole = name = name.strip()
    while True:
        short = re.sub(r"(?i)\s+(package|set-?up|installer|installation)\s*$", "", name)
        short = re.sub(r"(?i)\s*[(\[][^()\[\]]*\b(x64|x86|x86_64|amd64|win64|win32|64-?bit|32-?bit|64 ?bits|[a-z]{2}-[A-Z]{2}|(all|current) users?|remove only|user)\b[^()\[\]]*[)\]]\s*$", "", short)
        short = re.sub(r"(?i)[\s,_-]+(x64|x86|x86_64|win64|win32|64-?bit|32-?bit)\s*$", "", short)
        short = re.sub(r"(?i)[\s,_-]*(?:\s(?:64|32)\s)?\b(version|release|ver|v|build)?[\s.]*\d+(\.\d+)+[a-z]?\d*\s*$", "", short).strip(" ,-_")
        if short == name or not short:
            return name or whole
        name = short


def alike(one, other):
    """How well two names fit together, for example that of a setup and that of the program it installed."""
    first, second = set(slug(tidy(one)).split("-")), set(slug(tidy(other)).split("-"))
    return len(first & second) / max(len(first | second), 1) + (1 if slug(tidy(one)) == slug(tidy(other)) else 0)


def split_icon(text):
    m = re.match(r'^\s*"?(.*?)"?\s*(?:,\s*(-?\d+))?\s*$', text or "")
    return (m[1], int(m[2] or 0)) if m else ("", 0)


def apps(registry=None):
    """The programs Windows shows under "Installed apps"."""
    registry = registry or Registry()
    state = load(STATE, {"apps": {}})
    found = {}
    for where, start in (("system", UNINSTALL), ("system", UNINSTALL.replace("Software\\", "Software\\Wow6432Node\\")), ("user", UNINSTALL)):
        for key, v in registry.keys(where, start).items():
            name = str(v.get("DisplayName") or "").strip()
            ident = key[len(start):]
            if not name or "\\" in ident or v.get("SystemComponent") == 1 or v.get("ParentKeyName") or name.startswith(("Wine Mono", "Wine Gecko")):
                continue
            known = state["apps"].get(ident, {})
            icon, number = split_icon(v.get("DisplayIcon", ""))
            entry = {"id": known.get("winget") or ident, "key": ident, "name": known.get("name") or tidy(name),
                     "version": str(v.get("DisplayVersion") or known.get("version") or ""), "winget": known.get("winget", ""), "developer": str(v.get("Publisher") or ""),
                     "summary": str(v.get("Publisher") or "Windows program"), "size": int(v.get("EstimatedSize") or 0) * 1024, "folder": str(v.get("InstallLocation") or "").strip('" ') or known.get("folder", ""), "homepage": str(v.get("URLInfoAbout") or ""),
                     "remove": str(v.get("QuietUninstallString") or ""), "uninstall": str(v.get("UninstallString") or ""), "msi": v.get("WindowsInstaller") == 1}
            entry["icon"] = app_icon(icon, number) or menu_icon(entry) or ""
            found[ident] = entry
    for ident, known in state["apps"].items():  # programs without an installer that MaxOS put in place
        if known.get("portable") and os.path.isdir(known["portable"]):
            found[ident] = {"id": known.get("winget") or ident, "key": ident, "name": known["name"], "version": known.get("version", ""), "winget": known.get("winget", ""), "developer": "", "summary": "Windows program", "size": 0,
                            "folder": known["portable"], "homepage": "", "remove": "", "uninstall": "", "msi": False, "portable": True, "icon": app_icon(inside(known.get("program", "")), 0) or ""}
    return sorted(found.values(), key=lambda a: a["name"].lower())


GAME_FILES = re.compile(r"(?i)^(unityplayer|steam_api(64)?|galaxy(64)?|eossdk-win(32|64)-shipping|bink2?w(32|64)|fmod(ex|studio)?(64)?|physx.*|nvngx_dlss|sdl2?|openvr_api)\.dll$")
NO_GAMES = re.compile(r"(?i)^(vlc|mpc-?(hc|be)(64)?|kodi|potplayer.*|wmplayer|firefox|chrome|msedge|brave|opera|vivaldi|obs(32|64)?|blender.*|gimp.*|photoshop|powerpnt|steam|epicgameslauncher|battle\.net|discord|spotify)\.exe$")


def is_game(path):
    """Whether a program draws in 3D like a game: by what it loads and by the files beside it."""
    if NO_GAMES.match(os.path.basename(path)):
        return False
    try:
        if any(GAME_FILES.match(n) for n in os.listdir(os.path.dirname(path))):
            return True
        return bool(pe.Program(path).imports() & {"d3d8.dll", "d3d9.dll", "d3d10.dll", "d3d11.dll", "d3d12.dll", "ddraw.dll", "vulkan-1.dll", "xinput1_3.dll", "xinput1_4.dll", "xinput9_1_0.dll", "dinput8.dll"})
    except (OSError, ValueError, struct.error):
        return False


# Protection that works inside the Windows kernel, by the files it leaves beside a game
GUARDS = ((r"easyanticheat", "Easy Anti-Cheat", True), (r"^be(service|client)|battleye", "BattlEye", True), (r"^vg(c|k)\.|vanguard", "Riot Vanguard", False), (r"faceit", "FACEIT", False), (r"ricochet|^randgrid", "Ricochet", False),
          (r"xigncode|^xhunter", "XIGNCODE3", False), (r"gameguard|^npggnt|^gamemon", "nProtect GameGuard", False), (r"^eaanticheat", "EA anticheat", False))


def guard(folder):
    """(name, may work) of the anti-cheat beside a game."""
    try:
        names = os.listdir(folder)
    except OSError:
        return None
    for pattern, name, maybe in GUARDS:
        if any(re.search(pattern, n, re.I) for n in names):
            return name, maybe
    return None


def remember(app, new, **more):
    """Keeps what the registry doesn't say about a freshly installed program."""
    state = load(STATE, {"apps": {}})
    known = state["apps"].setdefault(app["key"], {})
    known.update(more)
    if not app["folder"]:
        for ident, _ in new:
            m = re.search(r"(?m)^X-MaxOS-Program=(.+)\\[^\\\n]+$", read(f"{MENU}/{ident}.desktop"))
            if m:
                known["folder"] = m[1]
                break
    save(STATE, state)


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def entries_of(app):
    """What a program has put into the Start menu: [{id, name, icon, program}]"""
    found = []
    for path in sorted(glob.glob(MENU + "/windows-*.desktop")):
        text = read(path)
        ident = os.path.basename(path)[:-8]
        if "\nNoDisplay=true" not in text and (f"\nX-MaxOS-Windows={app['id']}\n" in text or ident.startswith("windows-" + slug(app["name"]))):
            fields = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
            found.append({"id": ident, "name": fields.get("Name", ""), "icon": fields.get("Icon", ""), "program": fields.get("X-MaxOS-Program", "")})
    # The one that is called like the program itself comes first
    return sorted(found, key=lambda e: (e["name"].lower() != app["name"].lower(), not e["name"].lower().startswith(app["name"].lower()), e["name"].lower()))


def menu_icon(app):
    """Setup packages often name no icon; then the one of the entry in the Start menu fits."""
    return next((e["icon"] for e in entries_of(app) if e["icon"].startswith("/")), None)


# ---------------------------------------------------------------- icons

def draw_icon(path, number=0, size=256):
    """A PNG for a program, an icon file or a shortcut."""
    small = path.lower()
    if small.endswith(".ico"):
        with open(path, "rb") as f:
            return pe.best_picture(f.read(1 << 22), size)[1]
    if small.endswith(".png"):
        with open(path, "rb") as f:
            return f.read(1 << 22)
    ico = pe.Program(path).icon(number or None)
    return pe.best_picture(ico, size)[1] if ico else None


def app_icon(path, number=0):
    """The icon of a Windows program as a file for the Start menu; made once."""
    if not path:
        return None
    path = unix(path)
    try:
        info = os.stat(path)
    except (OSError, ValueError):
        return None
    name = hashlib.sha1(f"{path}|{number}|{info.st_mtime_ns}|{info.st_size}".encode()).hexdigest()[:20]
    target = f"{ICONS}/{name}.png"
    if os.path.exists(target):
        return target if os.path.getsize(target) else None
    os.makedirs(ICONS, exist_ok=True)
    try:
        data = draw_icon(path, number)
    except (OSError, ValueError, struct.error, IndexError):
        data = None
    with open(target, "wb") as f:  # an empty file means: has none, don't look again
        f.write(data or b"")
    return target if data else None


def remember_window(program, path):
    """The taskbar shows this icon for windows of programs without an entry in the Start menu."""
    icon = app_icon(path)
    link = f"{ICONS}/{os.path.basename(program).lower()}.png"
    if icon and (not os.path.islink(link) or os.readlink(link) != os.path.basename(icon)):
        if os.path.lexists(link):
            os.unlink(link)
        os.symlink(os.path.basename(icon), link)


# ---------------------------------------------------------------- the Start menu

UNWANTED = re.compile(r"(?i)\b(uninstall|remove|deinstall|website|web site|home ?page|on the web|online help|read ?me|licen[cs]e|release notes|change ?log|what'?s new|user'?s? guide|manual|documentation|faq|help|"
                      r"support|visit|donate|report a bug|url|repair|modify setup|safe mode|debug|command prompt|reset .*(preferences|settings|cache).*|skinned|deinstallieren|désinstaller|desinstalar)\b")


def links():
    """Every shortcut programs put into the Start menu or onto the desktop."""
    for folder, kind in ((DRIVE + "/ProgramData/Microsoft/Windows/Start Menu", "menu"), (f"{DRIVE}/users/{USER}/AppData/Roaming/Microsoft/Windows/Start Menu", "menu"),
                         (DRIVE + "/users/Public/Desktop", "desktop"), (PREFIX + "/shortcuts/original", "desktop"), (paths.folder("DESKTOP"), "desktop")):
        for here, _, names in os.walk(folder):
            for name in sorted(names):
                if name.lower().endswith(".lnk"):
                    yield f"{here}/{name}", kind
            if kind == "desktop":
                break


def quote(text):
    """For the Exec line of a .desktop file."""
    return '"' + re.sub(r'(["`$\\])', r"\\\1", text).replace("\\", "\\\\").replace("%", "%%") + '"'


def entry(fields):
    return "[Desktop Entry]\nType=Application\n" + "".join(f"{k}={str(v).replace(chr(10), ' ')}\n" for k, v in fields.items() if v not in ("", None))


def file_types(registry):
    """What programs registered for files: {program path in small letters: {extension: command}}."""
    classes = {}
    for where in ("system", "user"):
        classes.update({k[len("Software\\Classes\\"):].lower(): v for k, v in registry.keys(where, "Software\\Classes\\").items()})
    found = {}
    for key, v in classes.items():
        if not re.match(r"^\.[a-z0-9_+-]{1,12}$", key):
            continue
        kinds = [str(v.get("", ""))]
        kinds += [name for name in classes.get(key + "\\openwithprogids", {}) if name]
        for kind in kinds:
            command = str(classes.get(kind.lower() + "\\shell\\open\\command", {}).get("", "")) if kind else ""
            program = re.match(r'^\s*(?:"([^"]+)"|(\S+?\.exe))', command, re.I)
            if program:
                path = (program[1] or program[2]).lower()
                if not re.match(r"^(c:\\windows\\|%systemroot%|%windir%|c:\\program files( \(x86\))?\\(windows nt|internet explorer|windows media player)\\)", path) and "winebrowser" not in path:
                    found.setdefault(path, {}).setdefault(key[1:], command)
    return found


def mime_of(extension):
    """The type MaxOS knows for an extension; unknown ones get their own."""
    if not hasattr(mime_of, "known"):
        mime_of.known = {}
        try:
            with open("/usr/share/mime/globs2", encoding="utf-8") as f:
                for line in f:
                    parts = line.strip().split(":")
                    if len(parts) >= 3 and re.match(r"^\*\.[^*?\[]+$", parts[2]):
                        mime_of.known.setdefault(parts[2][2:].lower(), parts[1])
        except OSError:
            pass
    return mime_of.known.get(extension) or f"application/x-extension-{extension}"


def menu(registry=None):
    with Lock():
        return bring_menu_up_to_date(registry)


def bring_menu_up_to_date(registry):
    """Brings the Start menu in line with the Windows programs. Runs after every installation and
    whenever a program changes its shortcuts by itself. Gives back the new entries."""
    registry = registry or Registry()
    state = load(STATE, {"apps": {}})
    installed = apps(registry)
    types = file_types(registry)
    wanted, seen, desktop, used = {}, {}, [], set()
    everything = list(links())
    short = {}  # "Audacity 4.0" becomes "Audacity", unless two entries would then have the same name
    for path, _ in everything:
        name = os.path.basename(path)[:-4]
        short.setdefault(tidy(name).lower(), set()).add(name)
    for path, kind in everything:
        name = os.path.basename(path)[:-4]
        try:
            link = pe.Link(path)
        except (OSError, ValueError, struct.error):
            continue
        target = unix(link.target) if link.target else ""
        if not link.advertised and (not os.path.isfile(target) or not target.lower().endswith((".exe", ".bat", ".cmd", ".msc", ".jar"))):
            continue
        if UNWANTED.search(name) or re.search(r"(?i)(^|\\)(unins\w*|uninst\w*|uninstall\w*)\.exe$", link.target):
            continue
        same = (target.lower() or path, link.arguments)
        if same in seen:  # the same program in the menu and on the desktop
            if kind == "desktop":
                desktop.append((path, seen[same]))
            continue
        shown = tidy(name) if len(short[tidy(name).lower()]) == 1 else name
        ident = "windows-" + slug(shown)  # without the version, so that a pinned program stays pinned after an update
        if ident in wanted:
            ident += "-" + hashlib.sha1(path.encode()).hexdigest()[:4]
        seen[same] = ident
        owner = next((a for a in installed if a["folder"] and target.lower().startswith(unix(a["folder"]).rstrip("/").lower() + "/")), None) or next((a for a in installed if slug(a["name"]) == slug(name) or slug(name).startswith(slug(a["name"]) + "-")), None)
        icon_path, number = split_icon(link.icon)
        icon = app_icon(icon_path, link.icon_number or number) or app_icon(link.target)
        opens = types.get(link.target.lower(), {})
        used.add(link.target.lower())
        program = os.path.basename(target)
        wanted[ident] = {
            "Name": shown, "Comment": link.name.strip() if link.name.strip() and len(link.name) < 120 else (owner or {}).get("developer", ""), "Exec": f"maxos-wine start {ident} %F", "Icon": icon or "org.maxos.WindowsApps",
            "StartupWMClass": program.lower() if program.lower().endswith(".exe") else "", "Categories": "Game;X-Windows;" if target.lower().endswith(".exe") and is_game(target) else "X-Windows;", "MimeType": "".join(sorted({mime_of(e) + ";" for e in opens})),
            "X-MaxOS-Windows": (owner or {}).get("id", ""), "X-MaxOS-Link": path, "X-MaxOS-Program": link.target, "X-MaxOS-Folder": link.folder, "X-MaxOS-Arguments": link.arguments,
            "X-MaxOS-Opens": next(iter(opens.values()), "")}
        if kind == "desktop":
            desktop.append((path, ident))
    for path, opens in types.items():  # programs that open files but have no shortcut
        target = unix(path)
        if path in used or not os.path.isfile(target):
            continue
        ident = "windows-open-" + slug(path.rpartition("\\")[2][:-4])
        about = {}
        try:
            about = pe.Program(target).version()
        except (OSError, ValueError, struct.error):
            pass
        wanted.setdefault(ident, {"Name": about.get("FileDescription") or about.get("ProductName") or os.path.basename(target), "Exec": f"maxos-wine start {ident} %F", "Icon": app_icon(path) or "org.maxos.WindowsApps", "NoDisplay": "true",
                                  "StartupWMClass": path.rpartition("\\")[2], "MimeType": "".join(sorted({mime_of(e) + ";" for e in opens})), "X-MaxOS-Program": path, "X-MaxOS-Opens": next(iter(opens.values()))})
    for ident, known in state["apps"].items():
        if known.get("portable") and os.path.isfile(known.get("program", "")):
            wanted.setdefault("windows-" + slug(known["name"]), {"Name": known["name"], "Exec": f"maxos-wine start windows-{slug(known['name'])} %F", "Icon": app_icon(inside(known["program"])) or "org.maxos.WindowsApps",
                                                                 "StartupWMClass": os.path.basename(known["program"]).lower(), "Categories": "X-Windows;", "X-MaxOS-Windows": known.get("winget") or ident, "X-MaxOS-Program": inside(known["program"])})
    changed = False
    new = []
    for ident, fields in wanted.items():
        path = f"{MENU}/{ident}.desktop"
        if not os.path.exists(path) and not fields.get("NoDisplay"):
            new.append((ident, fields["Name"]))
        changed |= write(path, entry(fields))
    for path in glob.glob(MENU + "/windows-*.desktop"):
        if os.path.basename(path)[:-8] not in wanted:
            os.unlink(path)
            changed = True
    changed |= own_types({e for opens in types.values() for e in opens})
    desktop_links(desktop, wanted)
    if changed:
        subprocess.run(["update-desktop-database", "-q", MENU], check=False)
    return new


def own_types(extensions):
    """Tells MaxOS about file types only a Windows program knows."""
    folder = DATA + "/mime/packages"
    wanted = {f"maxos-windows-{e}.xml": e for e in extensions if mime_of(e).startswith("application/x-extension-")}
    changed = False
    for name, extension in wanted.items():
        changed |= write(f"{folder}/{name}", f'<?xml version="1.0" encoding="UTF-8"?>\n<mime-info xmlns="http://www.freedesktop.org/standards/shared-mime-info">\n  <mime-type type="application/x-extension-{extension}">\n'
                         f'    <comment>{extension.upper()} file</comment>\n    <glob pattern="*.{extension}"/>\n  </mime-type>\n</mime-info>\n')
    for path in glob.glob(folder + "/maxos-windows-*.xml"):
        if os.path.basename(path) not in wanted:
            os.unlink(path)
            changed = True
    if changed:
        subprocess.run(["update-mime-database", DATA + "/mime"], check=False, stderr=subprocess.DEVNULL)
    return changed


def desktop_links(found, wanted):
    """Shortcuts on the desktop become entries MaxOS can start, with their icon."""
    folder = paths.folder("DESKTOP")
    kept = f"{PREFIX}/shortcuts"
    here = {}
    for path, ident in found:
        here[ident] = path
        target = f"{folder}/{ident}.desktop"
        if not os.path.exists(target) and not os.path.exists(f"{kept}/{ident}"):
            write(target, entry(wanted[ident]))
            os.chmod(target, 0o755)
            write(f"{kept}/{ident}", path)  # shown once: whoever deletes it doesn't get it back
        if os.path.dirname(path) == folder:  # MaxOS can't use the original, and two icons confuse
            os.makedirs(f"{kept}/original", exist_ok=True)
            os.replace(path, f"{kept}/original/{os.path.basename(path)}")
    for path in glob.glob(folder + "/windows-*.desktop"):
        ident = os.path.basename(path)[:-8]
        if ident not in wanted:
            os.unlink(path)
            if os.path.exists(f"{kept}/{ident}"):
                os.unlink(f"{kept}/{ident}")
