# SPDX-License-Identifier: GPL-3.0-or-later
"""Translates between Windows paths and the folders of MaxOS.

  C:\\Users\\max\\Documents        /home/max/Documents
  C:\\Program Files               the program folder of the Windows apps
  C:\\                            the drive Windows apps see
  D:\\, E:\\ ...                   other drives, in the order they were connected
  Z:\\                            /
  \\\\server\\share                smb://server/share
  %USERPROFILE%, %TEMP% ...      as on Windows
"""
import os
import re
import subprocess

HOME = os.path.expanduser("~")
PREFIX = os.environ.get("WINEPREFIX") or os.path.join(os.environ.get("XDG_DATA_HOME") or HOME + "/.local/share", "maxos/windows/main")
DRIVE = PREFIX + "/drive_c"
USER = os.environ.get("USER") or os.path.basename(HOME)

# Folders whose name differs, and what xdg-user-dir calls them
KNOWN = {"desktop": "DESKTOP", "documents": "DOCUMENTS", "my documents": "DOCUMENTS", "downloads": "DOWNLOAD", "music": "MUSIC", "my music": "MUSIC",
         "pictures": "PICTURES", "my pictures": "PICTURES", "videos": "VIDEOS", "my videos": "VIDEOS", "templates": "TEMPLATES"}

_folders = {}


def folder(name):
    """A personal folder, such as DOCUMENTS, in the person's own language."""
    if not _folders:
        _folders["none"] = ""
        try:
            with open((os.environ.get("XDG_CONFIG_HOME") or HOME + "/.config") + "/user-dirs.dirs", encoding="utf-8") as f:
                for line in f:
                    m = re.match(r'XDG_(\w+)_DIR="(.*)"', line)
                    if m:
                        _folders[m[1]] = m[2].replace("$HOME", HOME)
        except OSError:
            pass
    return _folders.get(name) or f"{HOME}/{name.capitalize() + ('s' if name == 'DOWNLOAD' else '')}"


def variables():
    """The variables people type on Windows."""
    local = f"{DRIVE}/users/{USER}/AppData"
    return {"userprofile": HOME, "homepath": HOME, "homedrive": "", "username": USER, "computername": os.uname().nodename.upper(), "temp": "/tmp", "tmp": "/tmp",
            "appdata": local + "/Roaming", "localappdata": local + "/Local", "programdata": DRIVE + "/ProgramData", "allusersprofile": DRIVE + "/ProgramData",
            "programfiles": DRIVE + "/Program Files", "programfiles(x86)": DRIVE + "/Program Files (x86)", "systemroot": DRIVE + "/windows", "windir": DRIVE + "/windows",
            "systemdrive": "C:", "public": "/home/Public", "os": "MaxOS", "comspec": "cmd", "number_of_processors": str(os.cpu_count()), "path": os.environ.get("PATH", ""),
            "date": "", "time": "", "random": "", "cd": os.getcwd() if os.path.isdir(".") else "/"}


def expand(text):
    """Fills in %NAME%."""
    known = None

    def value(match):
        nonlocal known
        known = known or variables()
        name = match[1]
        return os.environ.get(name) or known.get(name.lower()) or os.environ.get(name.upper()) or match[0]
    return re.sub(r"%([\w()]+)%", value, text)


def match_case(path):
    """Windows ignores upper and lower case; find the file that is meant."""
    if os.path.lexists(path):
        return path
    here = "/"
    for part in [p for p in path.split("/") if p]:
        there = os.path.join(here, part)
        if not os.path.lexists(there):
            try:
                small = part.lower()
                there = next((os.path.join(here, n) for n in os.listdir(here) if n.lower() == small), there)
            except OSError:
                pass
        here = there
    return here


def drives():
    """Drives after C:, by letter."""
    found = []
    try:
        with open("/proc/self/mounts", encoding="utf-8") as f:
            for line in f:
                where = line.split()[1].replace("\\040", " ")
                if where.startswith(("/media/", "/run/media/", "/mnt/")):
                    found.append(where)
    except OSError:
        pass
    return dict(zip("DEFGHIJKLMNOPQRSTUVWXY", dict.fromkeys(found)))


def is_windows(text):
    return bool(re.match(r"""^["']?([A-Za-z]:([\\/]|$)|\\\\[^\\\s]+\\|\.{1,2}\\|~\\|%\w+%)""", text) or re.match(r"^[^\s/:'\"]+\\[^\s/]", text))


def to_unix(text):
    """The MaxOS path for a Windows path."""
    path = expand(text.strip().strip('"'))
    network = re.match(r"^\\\\([^\\?.]+)\\(.*)$", path)
    if network:
        return "smb://" + network[1] + "/" + network[2].replace("\\", "/")
    path = path.replace("\\", "/")
    drive = re.match(r"^([A-Za-z]):(/.*|)$", path)
    if not drive:
        return match_case(path) if path.startswith("/") else match_case(os.path.join(os.getcwd(), path)) if not os.path.lexists(path) else path
    letter, rest = drive[1].upper(), re.sub("/+", "/", drive[2]).rstrip("/")
    if letter == "Z":
        return match_case(rest or "/")
    if letter != "C":
        base = drives().get(letter)
        return match_case(base + rest) if base else f"/media/{USER}/{letter}{rest}"
    parts = rest.split("/")[1:]
    if parts and parts[0].lower() == "users":
        if len(parts) == 1:
            return "/home"
        home = HOME if parts[1].lower() in (USER.lower(), "%username%") else match_case("/home/" + parts[1])
        if len(parts) > 2 and parts[2].lower() == "appdata":
            return match_case(f"{DRIVE}/users/{USER}/" + "/".join(parts[2:]))
        if len(parts) > 2 and parts[2].lower() in KNOWN and home == HOME:
            return match_case("/".join([folder(KNOWN[parts[2].lower()]), *parts[3:]]))
        return match_case("/".join([home, *parts[2:]]))
    if parts and parts[0].lower() in ("temp", "tmp") and not os.path.isdir(f"{DRIVE}/{parts[0]}"):
        return match_case("/tmp" + rest[len(parts[0]) + 1:])
    if parts and not os.path.isdir(DRIVE) and os.path.lexists(match_case("/" + "/".join(parts))):
        return match_case("/" + "/".join(parts))
    return match_case(DRIVE + rest) if parts else (DRIVE if os.path.isdir(DRIVE) else "/")


def to_windows(path):
    """The Windows path for a MaxOS path."""
    path = os.path.abspath(path)
    if path == DRIVE or path.startswith(DRIVE + "/"):
        return "C:" + (path[len(DRIVE):].replace("/", "\\") or "\\")
    if path == "/home" or path.startswith("/home/"):
        return "C:\\Users" + path[5:].replace("/", "\\")
    for letter, where in drives().items():
        if path == where or path.startswith(where + "/"):
            return f"{letter}:" + (path[len(where):].replace("/", "\\") or "\\")
    return "Z:" + path.replace("/", "\\")


def reachable(path):
    """A path the kernel can open: network shares are mounted by GVfs first."""
    m = re.match(r"^smb://([^/]+)/([^/]+)(/.*)?$", path)
    if not m:
        return path
    base = f"/run/user/{os.getuid()}/gvfs/smb-share:server={m[1].lower()},share={m[2].lower()}"
    if not os.path.isdir(base):
        subprocess.run(["gio", "mount", f"smb://{m[1]}/{m[2]}"], check=False)
    return base + (m[3] or "")


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 2 and sys.argv[1] == "-w":
        print(to_windows(sys.argv[2]))
    else:
        for word in sys.argv[1:]:
            print(to_unix(word))
