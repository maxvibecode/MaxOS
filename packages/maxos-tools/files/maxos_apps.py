# SPDX-License-Identifier: GPL-3.0-or-later
"""Apps from every source: Debian, Flathub, AppImage files and Windows programs.

Used by the "app" command and, through it, by the App Store. An app is a dictionary with
source (system, flatpak, appimage, windows), id, name, summary, version and more where known.
"""
import glob
import gzip
import hashlib
import json
import os
import pwd
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

HOME = os.path.expanduser("~")
DATA = (os.environ.get("XDG_DATA_HOME") or HOME + "/.local/share")
CACHE = (os.environ.get("XDG_CACHE_HOME") or HOME + "/.cache") + "/maxos/apps"
OWN = DATA + "/maxos/appimages"
ADMIN = os.environ.get("MAXOS_APP_ADMIN") or "/usr/lib/maxos/app-admin"
FLATHUB = "https://flathub.org/api/v2/"
WINGET = "https://cdn.winget.microsoft.com/cache/source2.msix"
MANIFESTS = "https://raw.githubusercontent.com/microsoft/winget-pkgs/master/manifests/"
TITLES = {"system": "MaxOS", "flatpak": "Flathub", "appimage": "AppImage", "windows": "Windows"}

# Names people type -> the app they mean, where a search alone would not be sure
KNOWN = {
    "vscode": "flatpak:com.visualstudio.code", "code": "flatpak:com.visualstudio.code", "visual studio code": "flatpak:com.visualstudio.code", "vscodium": "flatpak:com.vscodium.codium",
    "chrome": "flatpak:com.google.Chrome", "google chrome": "flatpak:com.google.Chrome", "google-chrome": "flatpak:com.google.Chrome", "edge": "flatpak:com.microsoft.Edge", "brave": "flatpak:com.brave.Browser",
    "opera": "flatpak:com.opera.Opera", "vivaldi": "flatpak:com.vivaldi.Vivaldi", "firefox": "system:firefox-esr", "spotify": "flatpak:com.spotify.Client", "discord": "flatpak:com.discordapp.Discord",
    "slack": "flatpak:com.slack.Slack", "zoom": "flatpak:us.zoom.Zoom", "teams": "flatpak:com.github.IsmaelMartinez.teams_for_linux", "skype": "flatpak:com.github.IsmaelMartinez.teams_for_linux",
    "signal": "flatpak:org.signal.Signal", "telegram": "flatpak:org.telegram.desktop", "steam": "flatpak:com.valvesoftware.Steam", "heroic": "flatpak:com.heroicgameslauncher.hgl", "epic games": "flatpak:com.heroicgameslauncher.hgl",
    "lutris": "flatpak:net.lutris.Lutris", "bottles": "flatpak:com.usebottles.bottles", "minecraft": "flatpak:com.mojang.Minecraft", "obs": "system:obs-studio", "obs studio": "system:obs-studio",
    "word": "system:libreoffice", "excel": "system:libreoffice", "powerpoint": "system:libreoffice", "office": "system:libreoffice", "openoffice": "system:libreoffice", "onlyoffice": "flatpak:org.onlyoffice.desktopeditors",
    "photoshop": "system:gimp", "illustrator": "system:inkscape", "paint.net": "flatpak:com.github.PintaProject.Pinta", "premiere": "system:kdenlive", "davinci resolve": "system:kdenlive", "lightroom": "system:darktable",
    "acrobat": "system:okular", "adobe reader": "system:okular", "outlook": "system:thunderbird", "whatsapp": "flatpak:com.rtosta.zapzap", "dropbox": "flatpak:com.dropbox.Client", "onedrive": "system:onedrive",
    "7-zip": "system:7zip", "winrar": "system:7zip", "7z": "system:7zip", "java": "system:default-jre", "jdk": "system:default-jdk", "node": "system:nodejs", "python": "system:python3", "pip": "system:python3-pip", "golang": "system:golang-go",
    "rust": "system:rustup", "docker": "system:docker.io", "vim": "system:vim", "postman": "flatpak:com.getpostman.Postman", "android studio": "flatpak:com.google.AndroidStudio", "intellij": "flatpak:com.jetbrains.IntelliJ-IDEA-Community",
    "pycharm": "flatpak:com.jetbrains.PyCharm-Community", "nvidia-smi": "system:nvidia-smi", "torrent": "system:qbittorrent", "utorrent": "system:qbittorrent",
}
INSTEAD = {"photoshop": "Photoshop itself does not run here.", "illustrator": "Illustrator itself does not run here.", "premiere": "Premiere itself does not run here.", "lightroom": "Lightroom itself does not run here.",
           "word": "Microsoft Office runs in the browser at office.com or in the Windows machine.", "excel": "Microsoft Office runs in the browser at office.com or in the Windows machine.",
           "powerpoint": "Microsoft Office runs in the browser at office.com or in the Windows machine.", "office": "Microsoft Office runs in the browser at office.com or in the Windows machine.",
           "winrar": "7-Zip opens .rar files.", "skype": "Skype has ended; Teams took its place.", "epic games": "Heroic starts games of the Epic Games Store.", "adobe reader": "Okular opens PDF files, and so does Firefox.", "acrobat": "Okular opens PDF files, and so does Firefox."}


class Problem(Exception):
    """Something the person should read."""


def plain(text):
    return re.sub(r"[^a-z0-9+#]", "", text.lower())


def output(*command, **options):
    """What a program writes. When a list of packages is replaced or goes, apt can miss its file for a moment. Then it is asked again."""
    for _ in range(8):
        try:
            done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True, errors="replace", check=False, **options)
        except OSError:
            return ""
        if not done.returncode or "/var/lib/apt/lists/" not in done.stderr:
            break
        time.sleep(0.4)
    return done.stdout


def size_text(number):
    number = float(number or 0)
    for unit in ("bytes", "KB", "MB", "GB"):
        if number < 1000 or unit == "GB":
            return f"{number:.0f} {unit}" if number >= 100 or unit in ("bytes", "KB") else f"{number:.1f} {unit}"
        number /= 1000
    return ""


def bytes_of(text):
    """"1.2 GB" as a number"""
    found = re.match(r"([\d.,]+)\s*(\w+)", text.replace("\xa0", " "))
    return int(float(found[1].replace(",", "") if found[1].count(",") and "." in found[1] else found[1].replace(",", ".")) * {"bytes": 1, "B": 1, "kB": 1e3, "KB": 1e3, "MB": 1e6, "GB": 1e9}.get(found[2], 1)) if found else 0


def web(address, body=None, limit=20 << 20, timeout=15):
    """Reads an address. Says in plain words what is wrong when that fails."""
    headers = {"User-Agent": "MaxOS-app/1.0"}
    if body is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(body).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(address, data=body, headers=headers), timeout=timeout) as answer:
            return answer.read(limit)
    except urllib.error.HTTPError as problem:
        raise Problem("This app is not in the catalog." if problem.code == 404 else f"The catalog answered with error {problem.code}. Try again later.") from None
    except (urllib.error.URLError, OSError, TimeoutError):
        raise Problem("The internet can't be reached. Check the connection and try again.") from None


def download(address, target, tell, sha256=None, start=0.0, end=1.0, title="Downloading"):
    """Loads a file, checks it, and only then puts it in place."""
    if not address.startswith(("https://", "http://")):
        raise Problem("Only web addresses can be downloaded.")
    if address.startswith("http://") and not sha256:
        raise Problem("This address is not encrypted, so the file could be changed on its way. Use one with https.")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    # Two programs may want the same file at the same time
    part, sums = f"{target}.{os.getpid()}.part", hashlib.sha256()
    try:
        with urllib.request.urlopen(urllib.request.Request(address, headers={"User-Agent": "MaxOS-app/1.0"}), timeout=30) as answer, open(part, "wb") as f:
            total, done, told = int(answer.headers.get("Content-Length") or 0), 0, 0.0
            while block := answer.read(1 << 18):
                f.write(block)
                sums.update(block)
                done += len(block)
                if time.time() - told > 0.1:
                    told = time.time()
                    tell(start + (end - start) * (done / total if total else 0.5), f"{title}, {size_text(done)}" + (f" of {size_text(total)}" if total else ""))
    except urllib.error.HTTPError as problem:
        raise Problem(f"The file can't be downloaded: the server answered with error {problem.code}.") from None
    except (urllib.error.URLError, OSError, TimeoutError):
        raise Problem("The download was interrupted. Try again.") from None
    if sha256 and sums.hexdigest().lower() != sha256.lower():
        os.unlink(part)
        raise Problem("The downloaded file is not the one the catalog describes, so MaxOS did not use it. Try again later.")
    os.replace(part, target)
    return target


def desktop_file(path):
    """The facts of a .desktop file that matter here."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return {}
    main = re.split(r"(?m)^\[(?!Desktop Entry\])", text)[0]
    return dict(re.findall(r"(?m)^([\w-]+)\s*=\s*(.*?)\s*$", main))


def is_admin():
    if os.geteuid() == 0:
        return True
    return "sudo" in output("id", "-Gn").split()


def as_admin(tell, *words, program=ADMIN):
    """Runs the part that needs administrator rights and passes its progress on."""
    if os.geteuid() == 0:
        command = [program, *words]
    elif os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"):
        command = ["pkexec", program, *words]
    else:
        command = ["sudo", program, *words]
    follow(command, tell, refused=(126, 127) if command[0] == "pkexec" else ())


def follow(command, tell, refused=()):
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
    for line in process.stdout:
        try:
            told = json.loads(line)
            tell(told["part"], told["text"])
        except (ValueError, KeyError, TypeError):
            pass
    problem = process.stderr.read().strip()
    code = process.wait()
    if code in refused:
        raise Problem("Nothing was changed: permission was not given.")
    if code:
        raise Problem(problem.splitlines()[-1] if problem else "That did not work.")


# ---------------------------------------------------------------- Debian

def for_terminal(facts, block):
    """Whether a Debian package is a command without a window, as far as its facts tell"""
    tags = re.search(r"(?m)^Tag: (.*(?:\n .*)*)", block)
    tags = tags[1] if tags else ""
    needs = re.findall(r"(?:^|[,|]\s*)([a-z0-9][a-z0-9+.-]+)", facts.get("Depends", ""))
    if re.search(r"interface::(graphical|x11|3d)|uitoolkit::(?!ncurses)", tags) or any(
            re.search(r"^lib(gtk|gdk|qt|kf[56]|x11|xcb|wx|sdl|fltk|wayland|gl1|glut|webkit|motif)|(^|-)(qt\d*|gtk\d*|gui|x11|wx)(-|$)", n) for n in needs):
        return False
    return "interface::commandline" in tags or bool(needs) and all(n.startswith(("lib", "zlib")) for n in needs)


class System:
    source = "system"

    def ready(self):
        """Is there a list of packages? A fresh installation without internet has none."""
        return bool(glob.glob("/var/lib/apt/lists/*_Packages*"))

    def refresh(self, tell):
        as_admin(tell, "refresh")

    def look(self, tell):
        """Looks for updates of the whole system (maxos-update)."""
        as_admin(tell, "refresh", program="/usr/lib/maxos/admin")

    def prepare(self, tell):
        """Lets maxos-update get them ready in the background. The next restart puts them in place."""
        as_admin(tell, "update", program="/usr/lib/maxos/admin")

    def base(self):
        """Packages that came with MaxOS, so that lists only show what people added."""
        try:
            with open("/usr/share/maxos/base-packages", encoding="utf-8") as f:
                return set(f.read().split())
        except OSError:
            return set()

    def show(self, names):
        """Facts from apt about packages, in the order that was asked for."""
        names = [n for n in names if re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", n)]
        found = {}
        if names:
            for block in output("apt-cache", "show", "--no-all-versions", *names).split("\n\n"):
                facts = dict(re.findall(r"(?m)^([\w-]+): (.*)$", block))
                if "Package" in facts:
                    more = re.search(r"(?m)^Description(?:-\w+)?: .*\n((?: .*\n?)*)", block + "\n")
                    found.setdefault(facts["Package"], {"source": self.source, "shell": for_terminal(facts, block), "id": facts["Package"], "name": facts["Package"], "summary": facts.get("Description-en") or facts.get("Description", ""), "version": facts.get("Version", ""), "size": int(facts.get("Size", 0)),
                                                        "installed_size": int(facts.get("Installed-Size", 0)) * 1024, "homepage": facts.get("Homepage", ""), "description": re.sub(r"(?m)^ \.?", "", more[1]).strip() if more else ""})
        have = self.versions(found)
        for name, app in found.items():
            app["installed"] = name in have
        return [found[n] for n in dict.fromkeys(names) if n in found]

    def versions(self, names):
        text = output("dpkg-query", "-W", "-f", "${db:Status-Abbrev}\t${Package}\t${Version}\n", *names) if names else ""
        return {p[1]: p[2] for p in (line.split("\t") for line in text.splitlines()) if len(p) == 3 and p[0].startswith("ii")}

    def find(self, name):
        small = name.lower().replace(" ", "-")
        return self.show(dict.fromkeys([small, small.replace("-", ""), small.replace("_", "-")]))[:1]

    def search(self, word, limit=12):
        """Programs whose name or short description has the word; libraries come last."""
        words = word.lower().split()
        rows = []
        for line in output("apt-cache", "search", *[re.escape(w) for w in words]).splitlines():
            name, _, about = line.partition(" - ")
            joined = plain(word)
            minor = bool(re.search(r"^lib|^(python3|ruby|golang|node|r|elpa|fonts|texlive)-|-(dev|doc|dbg|data|common|l10n|plugins?|locale|i18n|lang|help)(-|$)", name))
            hit = 0 if plain(name) == joined else 1 if plain(name).startswith(joined) else 2 if joined in plain(name) else 3 if all(w in about.lower() for w in words) else 4
            rows.append((minor, hit, len(name), name))
        rows = sorted(r for r in rows if r[1] < 4)
        main = [r for r in rows if not r[0]]
        # Libraries, translations and the like only when there is hardly anything else
        return self.show([r[3] for r in (main if len(main) > 2 else rows)][:limit])

    def list(self, everything=False):
        """What people added themselves. Packages without a window are included, because "app" installed them."""
        manual, base = set(output("apt-mark", "showmanual").split()), self.base()
        names = manual if everything else manual - base
        text = output("dpkg-query", "-W", "-f", "${db:Status-Abbrev}\t${Package}\t${Version}\t${Installed-Size}\t${binary:Summary}\n")
        rows = [line.split("\t") for line in text.splitlines()]
        return [{"source": self.source, "id": r[1], "name": self.title(r[1]), "summary": r[4], "version": r[2], "installed_size": int(r[3] or 0) * 1024, "installed": True} for r in rows if len(r) == 5 and r[0].startswith("ii") and r[1] in names]

    def title(self, package):
        path = f"/usr/share/applications/{package}.desktop"
        return desktop_file(path).get("Name", package) if os.path.exists(path) else package

    def owner(self, desktop_id):
        """The package behind an entry of the Start menu."""
        for folder in ("/usr/share/applications", "/usr/local/share/applications"):
            path = f"{folder}/{desktop_id}.desktop"
            if os.path.exists(path):
                return output("dpkg-query", "-S", path).split(":")[0].split(",")[0].strip()
        return ""

    def updates(self):
        try:
            found = json.loads(output("maxos-update", "status", "--json") or "{}")
        except ValueError:
            return []
        return [{"source": self.source, "id": u["name"], "name": u["title"], "version": u["new"], "size": u.get("size", 0), "security": u["security"]} for u in found.get("updates", []) if u["old"]]

    def needs(self, name):
        """What has to be downloaded and what it takes on the disk, with everything the app needs."""
        with tempfile.TemporaryDirectory() as place:  # even to count, apt wants a folder for downloads, and only root may make the usual one
            os.mkdir(place + "/partial")
            text = output("apt-get", "install", "--assume-no", "-o", "Debug::NoLocking=1", "-o", f"Dir::Cache::archives={place}", "--no-install-recommends", name,
                          env={**os.environ, "LC_ALL": "C"})
        number = r"([\d.,]+ ?[kMG]?B)"
        load = re.search(f"Need to get {number}", text) or re.search(f"Download size: {number}", text)
        disk = re.search(f"After this operation, {number} of additional", text) or re.search(f"Space needed: {number}", text)
        return bytes_of(load[1]) if load else 0, bytes_of(disk[1]) if disk else 0

    def install(self, app, tell):
        as_admin(tell, "install", app["id"])

    def remove(self, app, tell):
        as_admin(tell, "remove", app["id"])

    def update(self, apps, tell):
        as_admin(tell, "update", *[a["id"] for a in apps])

    def way_in(self, package):
        """How somebody starts what is in a package: its entries in the Start menu and its commands, the best one first"""
        names = output("dpkg-query", "-L", package).splitlines()
        entries = [n for n in names if re.fullmatch(r"/usr/share/applications/[^/]+\.desktop", n) and desktop_file(n).get("NoDisplay") != "true"]
        programs = [n for n in names if re.fullmatch(r"/usr/(games|bin)/[^/]+", n)]
        return sorted(entries, key=lambda e: (package not in e, len(e))), sorted(programs, key=lambda e: (os.path.basename(e) != package, len(e)))

    def open(self, app):
        entries, programs = self.way_in(app["id"])
        if entries:
            os.execvp("gio", ["gio", "launch", entries[0]])
        if programs and sys.stdin.isatty() and sys.stdout.isatty():
            os.execv(programs[0], [os.path.basename(programs[0])])
        if programs:
            os.execvp("maxos-terminal", ["maxos-terminal", "--stay", "-e", programs[0]])
        raise Problem(f"{app['name']} has nothing to open.")


# ---------------------------------------------------------------- Flathub

class Flatpak:
    source = "flatpak"

    def scope(self):
        # People without administrator rights install for themselves
        return "--system" if is_admin() else "--user"

    def row(self, hit):
        return {"source": self.source, "id": hit.get("app_id") or hit.get("id", ""), "name": hit.get("name", ""), "summary": hit.get("summary", ""), "icon": hit.get("icon", ""), "developer": hit.get("developer_name", ""), "verified": bool(hit.get("verification_verified")),
                "installs": hit.get("installs_last_month") or 0, "license": hit.get("project_license") or "", "free": hit.get("is_free_license", True)}

    def search(self, word, limit=12):
        found = json.loads(web(FLATHUB + "search", {"query": word, "hits_per_page": limit}))
        have = {a["id"] for a in self.list()}
        rows = [self.row(h) for h in found.get("hits", []) if h.get("type", "desktop-application") in ("desktop-application", "desktop", "console-application")]
        for r in rows:
            r["installed"] = r["id"] in have
        return rows

    def find(self, name):
        """Only a sure hit: the id, or the same name."""
        if re.fullmatch(r"[A-Za-z][\w-]*(\.[\w-]+){2,}", name):
            return [self.info(name)]
        rows = self.search(name)
        same = [r for r in rows if plain(name) in (plain(r["name"]), plain(r["id"].split(".")[-1]))]
        return same[:1]

    def info(self, name):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(2) as pool:
            about, facts = pool.map(lambda part: json.loads(web(f"{FLATHUB}{part}/{urllib.parse.quote(name)}")), ("appstream", "summary"))
        releases = about.get("releases") or [{}]
        shots = [max(s["sizes"], key=lambda z: min(int(z["width"]), 1300))["src"] for s in about.get("screenshots") or [] if s.get("sizes")]
        return {"source": self.source, "id": about.get("id", name), "name": about.get("name", name), "summary": about.get("summary", ""), "description": about.get("description", ""), "icon": about.get("icon", ""), "developer": about.get("developer_name", ""),
                "version": releases[0].get("version", ""), "size": facts.get("download_size", 0), "installed_size": facts.get("installed_size", 0), "license": about.get("project_license", ""), "free": about.get("is_free_license", True), "homepage": (about.get("urls") or {}).get("homepage", ""),
                "screenshots": shots, "color": next((b["value"] for b in about.get("branding") or [] if b.get("scheme_preference") == "dark"), ""), "permissions": (facts.get("metadata") or {}).get("permissions", {}), "runtime": (facts.get("metadata") or {}).get("runtime", ""), "installed": about.get("id", name) in {a["id"] for a in self.list()}}

    def list(self, everything=False):
        rows = [line.split("\t") for line in output("flatpak", "list", "--app", "--columns=application,name,version,size,installation").splitlines()]
        return [{"source": self.source, "id": r[0], "name": r[1], "version": r[2], "installed_size": bytes_of(r[3]), "installed": True, "scope": "--user" if r[4] == "user" else "--system"} for r in rows if len(r) == 5]

    def shared(self, runtime):
        """What the parts take that apps of one kind share, when they are not here yet: (download, disk)"""
        if not runtime or os.path.isdir(f"/var/lib/flatpak/runtime/{runtime}") or os.path.isdir(f"{DATA}/flatpak/runtime/{runtime}"):
            return 0, 0
        text = output("flatpak", "remote-info", "--system", "flathub", "runtime/" + runtime, env={**os.environ, "LC_ALL": "C.UTF-8"})
        load, disk = re.search(r"Download(?: Size)?: (.+)", text), re.search(r"Installed(?: Size)?: (.+)", text)
        return bytes_of(load[1]) if load else 0, bytes_of(disk[1]) if disk else 0

    def updates(self, *scope):
        rows = [line.split("\t") for line in output("flatpak", "remote-ls", *scope, "--updates", "--app", "--columns=application,name,version,download-size").splitlines()]
        return [{"source": self.source, "id": r[0], "name": r[1], "version": r[2], "size": bytes_of(r[3])} for r in rows if len(r) == 4]

    def run(self, tell, *words):
        """Flatpak only tells how far it is when it writes to a terminal."""
        import pty
        import select
        pid, fd = pty.fork()
        if pid == 0:
            os.environ.update({"LC_ALL": "C.UTF-8", "TERM": "xterm", "COLUMNS": "120"})
            os.execvp("flatpak", ["flatpak", *words])
        text, step, steps = "", 1, 1
        while True:
            try:
                if not select.select([fd], [], [], 600)[0]:
                    break
                got = os.read(fd, 4096)
            except OSError:
                break
            if not got:
                break
            text = (text + got.decode(errors="replace"))[-4000:]
            count = re.findall(r"(\d+)/(\d+)", text)
            parts = re.findall(r"(\d+)%", text)
            if count:
                step, steps = int(count[-1][0]), max(1, int(count[-1][1]))
            if parts:
                tell(min(0.99, (step - 1 + int(parts[-1]) / 100) / steps), "Removing" if words[0] == "uninstall" else "Downloading and installing")
        code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
        if code:
            lines = [re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", s).strip() for s in re.split(r"[\r\n]+", text)]
            reason = next((s for s in reversed(lines) if s.lower().startswith(("error", "fehler"))), lines[-1] if lines else "")
            if re.search("not authorized|authentication|dismissed", reason, re.I):
                raise Problem("Nothing was changed: permission was not given.")
            if re.search("resolve|connect|network", reason, re.I):
                raise Problem("The internet can't be reached. Check the connection and try again.")
            raise Problem(re.sub(r"(?i)^error:\s*", "", reason) or "Flatpak could not do that.")

    def install(self, app, tell):
        tell(0, "Looking up what is needed")
        scope = self.scope()
        if scope == "--user" and "flathub" not in output("flatpak", "remotes", "--user"):
            subprocess.run(["flatpak", "remote-add", "--user", "--if-not-exists", "flathub", "/usr/share/maxos/flathub.flatpakrepo"], check=False)
        self.run(tell, "install", scope, "-y", *(["--from", app["file"]] if app.get("file") else ["flathub", app["id"]]))

    def remove(self, app, tell):
        self.run(tell, "uninstall", app.get("scope") or "--system", "-y", app["id"])
        self.run(tell, "uninstall", app.get("scope") or "--system", "-y", "--unused")

    def update(self, apps, tell):
        self.run(tell, "update", "-y", *[a["id"] for a in apps])

    def open(self, app):
        os.execvp("flatpak", ["flatpak", "run", app["id"]])


# ---------------------------------------------------------------- AppImage files

class AppImage:
    source = "appimage"

    def sections(self, f):
        """Name, place and length of the parts of a Linux program."""
        f.seek(0)
        head = f.read(64)
        if head[:4] != b"\x7fELF" or head[4] != 2:
            raise Problem("This is not an AppImage for 64-bit computers.")
        at, size, count, names = (int.from_bytes(head[a:b], "little") for a, b in ((40, 48), (58, 60), (60, 62), (62, 64)))
        f.seek(at)
        rows = [f.read(size) for _ in range(count)]
        places = [(int.from_bytes(r[0:4], "little"), int.from_bytes(r[24:32], "little"), int.from_bytes(r[32:40], "little")) for r in rows]
        f.seek(places[names][1])
        text = f.read(places[names][2])
        return {text[n:text.index(b"\0", n)].decode(errors="replace"): (o, s) for n, o, s in places}, at + size * count

    def look(self, path):
        """Reads name and icon out of the file without running it."""
        with open(path, "rb") as f:
            if f.read(11)[8:10] != b"AI":
                raise Problem("This file is not an AppImage.")
            sections, end = self.sections(f)
            info = ""
            if ".upd_info" in sections:
                f.seek(sections[".upd_info"][0])
                info = f.read(sections[".upd_info"][1]).split(b"\0")[0].decode(errors="replace")
            f.seek(end)
            image = f.read(12)
            built = int.from_bytes(image[8:], "little") if image[:4] == b"hsqs" else 0  # when its maker packed it
        folder = CACHE + "/look"
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(CACHE, exist_ok=True)
        subprocess.run(["unsquashfs", "-q", "-n", "-no-xattrs", "-o", str(end), "-d", folder, path, "*.desktop", ".DirIcon", "*.png", "*.svg", "usr/share/applications/*.desktop", "usr/share/icons/hicolor/*/apps/*", "usr/share/pixmaps/*"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        root = os.path.realpath(folder) + "/"

        def inside(file):
            """The real place of a file, unless a link leads out of the app."""
            real = os.path.realpath(file)
            return real if real.startswith(root) and os.path.isfile(real) else ""
        entry = next(filter(None, map(inside, sorted(glob.glob(folder + "/*.desktop")) + sorted(glob.glob(folder + "/usr/share/applications/*.desktop")))), "")
        facts = desktop_file(entry)
        icon = facts.get("Icon", "")
        named = glob.escape(icon) or "?*"
        sizes = sorted(glob.glob(f"{folder}/usr/share/icons/hicolor/*/apps/{named}.*"), key=lambda p: -int((re.search(r"/(\d+)x", p) or [0, 0])[1]))
        pictures = list(filter(None, map(inside, [f"{folder}/{icon}.svg", *sizes, f"{folder}/{icon}.png", folder + "/.DirIcon"])))
        return {"source": self.source, "name": facts.get("Name") or re.sub(r"[-_.]?(x86_64|amd64|linux|appimage|\d[\w.]*)", "", os.path.basename(path), flags=re.I).strip("-_. ") or "App", "summary": facts.get("Comment", ""), "version": facts.get("X-AppImage-Version", ""), "entry": entry, "picture": pictures[0] if pictures else "",
                "update_info": info, "size": os.path.getsize(path), "built": built if 1262304000 < built < time.time() else 0}

    def list(self, everything=False):
        rows = []
        for path in sorted(glob.glob(OWN + "/*.json")):
            try:
                with open(path, encoding="utf-8") as f:
                    rows.append({**json.load(f), "installed": True})
            except (OSError, ValueError):
                pass
        return rows

    def find(self, name):
        return []

    def search(self, word, limit=12):
        return []

    def install(self, app, tell):
        path = app["file"]
        tell(0.7, "Reading the app")
        facts = self.look(path)
        name = re.sub(r"[^\w-]+", "-", facts["name"].lower()).strip("-") or "app"
        os.makedirs(OWN, exist_ok=True)
        target = f"{OWN}/{name}.AppImage"
        if os.path.realpath(path) != os.path.realpath(target):
            shutil.copyfile(path, target + ".new")
            os.chmod(target + ".new", 0o755)
            os.replace(target + ".new", target)
        icon = ""
        if facts["picture"]:
            with open(facts["picture"], "rb") as f:
                kind = "png" if f.read(8).startswith(b"\x89PNG") else "svg"
            icon = f"{OWN}/{name}.{kind}"
            shutil.copyfile(facts["picture"], icon)
        try:
            with open(facts["entry"], encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            text = f"[Desktop Entry]\nType=Application\nName={facts['name']}\nExec=app\n"
        text = re.sub(r"(?m)^(TryExec|X-AppImage-\w+|DBusActivatable)=.*\n?", "", text)
        text = re.sub(r"(?m)^Exec=\S*", lambda _: f'Exec="{target}"', text)
        text = re.sub(r"(?m)^Icon=.*", lambda _: f"Icon={icon or 'org.maxos.App'}", text)
        os.makedirs(DATA + "/applications", exist_ok=True)
        with open(f"{DATA}/applications/appimage-{name}.desktop", "w", encoding="utf-8") as f:
            f.write(text)
        app.update({"id": "appimage-" + name, "name": facts["name"], "version": facts["version"], "summary": facts["summary"]})
        with open(f"{OWN}/{name}.json", "w", encoding="utf-8") as f:
            json.dump({"source": self.source, "id": app["id"], "name": app["name"], "summary": app["summary"], "version": app["version"], "installed_size": facts["size"], "update_info": facts["update_info"], "from": app.get("address", ""), "path": target, "icon": icon, "changed": facts["built"] or int(time.time())}, f)
        output("update-desktop-database", DATA + "/applications")

    def remove(self, app, tell):
        name = app["id"].removeprefix("appimage-")
        for path in (f"{OWN}/{name}.AppImage", f"{OWN}/{name}.png", f"{OWN}/{name}.svg", f"{OWN}/{name}.json", f"{DATA}/applications/appimage-{name}.desktop"):
            if os.path.exists(path):
                os.unlink(path)

    def newer(self, app):
        """Many AppImages tell where their next version is, mostly at GitHub."""
        parts = app.get("update_info", "").split("|")
        if parts[0] == "gh-releases-zsync" and len(parts) == 5:
            user, repository, tag, pattern = parts[1:]
            answer = json.loads(web(f"https://api.github.com/repos/{urllib.parse.quote(user)}/{urllib.parse.quote(repository)}/releases/" + ("latest" if tag == "latest" else "tags/" + urllib.parse.quote(tag))))
            wanted = re.escape(pattern.removesuffix(".zsync")).replace(r"\*", ".*")
            for asset in answer.get("assets", []):
                if re.fullmatch(wanted, asset["name"]):
                    stamp = time.mktime(time.strptime(asset["updated_at"], "%Y-%m-%dT%H:%M:%SZ")) - time.timezone
                    has, offered = ([int(n) for n in found[1].split(".")] if (found := re.match(r"v?(\d+(?:\.\d+)+)", v)) else [] for v in (app.get("version", ""), answer.get("tag_name", "")))
                    # The numbers decide. Without them, or for a new build with the same number, it is the date.
                    if asset["size"] != app.get("installed_size") and (offered > has if has and offered and has != offered else stamp > app.get("changed", 0)):
                        return {**app, "version": answer.get("tag_name", "").lstrip("v"), "address": asset["browser_download_url"], "size": asset["size"], "sha256": (asset.get("digest") or "").removeprefix("sha256:")}
        return None

    def updates(self):
        found = []
        for app in self.list():
            try:
                new = self.newer(app)
            except (Problem, ValueError, KeyError):
                continue
            if new:
                found.append(new)
        return found

    def update(self, apps, tell):
        for app in apps:
            path = download(app["address"], f"{CACHE}/{app['id']}.AppImage", tell, app.get("sha256") or None, 0, 0.7)
            self.install({"file": path, "address": app["address"]}, tell)
            os.unlink(path)

    def open(self, app):
        path = app.get("path") or f"{OWN}/{app['id'].removeprefix('appimage-')}.AppImage"
        os.execv(path, [path])


# ---------------------------------------------------------------- Windows programs

class Windows:
    """Installed by the Windows layer. The catalog is the public list of winget (MIT license);
    every entry names the maker's own download address and the checksum of the file."""
    source = "windows"

    def wine(self, *words):
        try:
            return json.loads(output("maxos-wine", *words, "--json") or "[]")
        except ValueError:
            return []

    def index(self):
        """The catalog, at most a week old."""
        import sqlite3
        import zipfile
        path = CACHE + "/winget.db"
        if not os.path.exists(path) or time.time() - os.path.getmtime(path) > 7 * 86400:
            pack_file, new = f"{CACHE}/winget.{os.getpid()}", f"{path}.{os.getpid()}"
            try:
                download(WINGET, pack_file, lambda *_: None)
                with zipfile.ZipFile(pack_file) as pack, open(new, "wb") as f:
                    shutil.copyfileobj(pack.open("Public/index.db"), f)
                os.replace(new, path)
                os.unlink(pack_file)
            except (Problem, OSError, KeyError, zipfile.BadZipFile):
                if not os.path.exists(path):
                    raise Problem("The list of Windows programs can't be loaded right now.") from None
        return sqlite3.connect(f"file:{path}?mode=ro", uri=True)

    def row(self, r):
        return {"source": self.source, "id": r[0], "name": r[1], "version": r[2], "summary": r[0].split(".")[0], "installed": False}

    def find(self, name):
        with self.index() as d:
            rows = d.execute("select id, name, latest_version from packages where id = ?1 collate nocase or moniker = ?1 collate nocase or name = ?1 collate nocase order by length(id)", (name,)).fetchall()
            rows = rows or d.execute("select id, name, latest_version from packages where rowid in (select package from norm_names2 where norm_name = ?) order by length(id)", (plain(name),)).fetchall()
        return [self.row(r) for r in rows[:1]]

    def search(self, word, limit=12):
        like = "%" + word.replace("%", "") + "%"
        with self.index() as d:
            rows = d.execute("select id, name, latest_version from packages where name like ?1 or id like ?1 or moniker like ?1 order by (moniker = ?2 collate nocase) desc, (name = ?2 collate nocase) desc, (name like ?3) desc, length(name) limit ?4", (like, word, word + "%", limit)).fetchall()
        return [self.row(r) for r in rows]

    def facts(self, app):
        """What the maker says about the program, as far as the catalog has it"""
        path = app["id"][0].lower() + "/" + "/".join(urllib.parse.quote(p, safe="") for p in app["id"].split("."))
        try:
            text = web(f"{MANIFESTS}{path}/{urllib.parse.quote(app['version'], safe='')}/{urllib.parse.quote(app['id'], safe='')}.locale.en-US.yaml").decode(errors="replace").replace("\r", "")
        except Problem:
            return {}
        facts = {k: v.strip("'\"") for k, v in re.findall(r"(?m)^(\w+):[ \t]+([^|>\s].*?)\s*$", text)}
        long = re.search(r"(?m)^Description:[ \t]*[|>][-+]?\n((?:[ \t]+.*\n?|\n)+)", text)
        free = re.search(r"(?i)GPL|MIT|BSD|Apache|MPL|zlib|ISC|public domain|unlicense|artistic|creative", facts.get("License", ""))
        return {"summary": facts.get("ShortDescription", app["summary"]), "description": re.sub(r"(?m)^[ \t]+", "", long[1]).strip() if long else facts.get("Description", ""), "developer": facts.get("Publisher", ""),
                "license": facts.get("License", ""), "free": bool(free), "homepage": facts.get("PackageUrl") or facts.get("PublisherUrl", "")}

    def manifest(self, app):
        """Which file to load. The lists are YAML; this reads the few lines that are needed."""
        path = app["id"][0].lower() + "/" + "/".join(urllib.parse.quote(p, safe="") for p in app["id"].split("."))
        text = web(f"{MANIFESTS}{path}/{urllib.parse.quote(app['version'], safe='')}/{urllib.parse.quote(app['id'], safe='')}.installer.yaml").decode(errors="replace").replace("\r", "")
        head, _, rest = text.partition("\nInstallers:")
        common = dict(re.findall(r"(?m)^\s*(\w+):[ \t]+(.+?)\s*$", head))
        found = []
        for block in re.split(r"(?m)^\s{0,2}- (?=\w+: )", rest)[1:]:
            block = re.split(r"\n(?=\w)", block)[0]
            facts = {**common, **dict(re.findall(r"(?m)^\s*(?:- )?(\w+):[ \t]+(.+?)\s*$", block))}
            if facts.get("InstallerUrl"):
                found.append({k: v.strip("'\"") for k, v in facts.items()})
        rank = {"x64": 0, "neutral": 1, "x86": 2}
        kinds = {"msi": 0, "wix": 0, "nullsoft": 1, "inno": 1, "burn": 2, "exe": 3, "portable": 4, "zip": 5}
        found = [f for f in found if f.get("Architecture", "").lower() in rank and f.get("InstallerType", "").lower() in kinds]
        if not found:
            raise Problem(f"{app['name']} only comes in a form that MaxOS can't install (a Microsoft Store package or for another kind of processor).")
        return min(found, key=lambda f: (rank[f["Architecture"].lower()], f.get("Scope") == "user", kinds[f["InstallerType"].lower()]))

    def install(self, app, tell):
        if app.get("file"):
            tell(0.5, "Starting the installer")
            follow(["maxos-wine", "install", "--json", app["file"]], tell)
            return
        tell(0, "Looking up the installer")
        choice = self.manifest(app)
        ending = {"msi": "msi", "wix": "msi", "zip": "zip"}.get(choice["InstallerType"].lower(), "exe")
        path = download(choice["InstallerUrl"], f"{CACHE}/{re.sub(r'[^A-Za-z0-9._+-]', '-', app['id'])}.{ending}", tell, choice.get("InstallerSha256"), 0.02, 0.6)
        try:
            tell(0.6, f"Installing {app['name']}")
            words = ["--silent"] + [w for name, key in (("--switches", "Silent"), ("--custom", "Custom"), ("--nested", "RelativeFilePath"), ("--alias", "PortableCommandAlias")) if choice.get(key) for w in (name, choice[key])]
            follow(["maxos-wine", "install", "--json", "--kind", choice["InstallerType"].lower(), "--id", app["id"], "--name", app["name"], "--app-version", app["version"], *words, path], lambda part, text: tell(0.6 + part * 0.39, text))
        finally:
            os.unlink(path)

    def list(self, everything=False):
        return [{"source": self.source, "installed": True, **a} for a in self.wine("apps")]

    def entry(self, ident):
        """What the Start menu knows about a program"""
        path = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "applications", ident + ".desktop")
        try:
            with open(path, encoding="utf-8") as f:
                return dict(line.rstrip("\n").split("=", 1) for line in f if "=" in line)
        except OSError:
            return None

    def remove(self, app, tell):
        tell(0.2, "Starting the uninstaller")
        follow(["maxos-wine", "uninstall", "--json", app["id"]], tell)

    def updates(self):
        apps = [a for a in self.list() if a.get("winget")]
        if not apps:
            return []
        found = []
        with self.index() as d:
            for a in apps:
                new = d.execute("select id, name, latest_version from packages where id = ?", (a["winget"],)).fetchone()
                if new and a.get("version") and numbers(new[2]) > numbers(a["version"]):
                    found.append(self.row(new))
        return found

    def update(self, apps, tell):
        for a in apps:
            self.install(a, tell)

    def open(self, app):
        os.execvp("maxos-wine", ["maxos-wine", "start", app["id"]])


def numbers(version):
    return [int(n) for n in re.findall(r"\d+", version)]


SOURCES = {s.source: s for s in (System(), Flatpak(), AppImage(), Windows())}
FROM = {"apt": "system", "debian": "system", "deb": "system", "maxos": "system", "system": "system", "flatpak": "flatpak", "flathub": "flatpak", "appimage": "appimage", "windows": "windows", "wine": "windows", "winget": "windows", "exe": "windows"}


# ---------------------------------------------------------------- finding what somebody means

def from_file(path):
    """An app out of a file that somebody has."""
    small = path.lower()
    app = {"file": os.path.abspath(path), "id": os.path.basename(path), "name": os.path.basename(path)}
    if small.endswith(".deb"):
        facts = dict(re.findall(r"(?m)^([\w-]+): (.*)$", output("dpkg-deb", "-f", path)))
        if not facts:
            raise Problem("This .deb file is damaged.")
        return {**app, "source": "system", "id": facts.get("Package", ""), "name": facts.get("Package", ""), "version": facts.get("Version", ""), "summary": facts.get("Description", "")}
    if small.endswith(".appimage"):
        return {**app, "source": "appimage"}
    if small.endswith((".flatpakref", ".flatpak")):
        facts = {}
        if small.endswith("ref"):
            with open(path, encoding="utf-8", errors="replace") as f:
                facts = dict(re.findall(r"(?m)^(\w+)=(.*?)\s*$", f.read(1 << 16)))
            app["flathub"] = facts.get("Url", "").startswith("https://dl.flathub.org/")
            if app["flathub"] and " from " in facts.get("Title", ""):  # "org.gnome.Mines from flathub"
                facts["Title"] = facts.get("Name", "").split(".")[-1]
        return {**app, "source": "flatpak", "id": facts.get("Name", app["id"]), "name": facts.get("Title") or facts.get("Name", app["name"]), "summary": facts.get("Comment", ""), "homepage": facts.get("Homepage", ""), "icon": facts.get("Icon", "")}
    if small.endswith((".exe", ".msi")):
        return {**app, "source": "windows"}
    if small.endswith(".rpm"):
        raise Problem("This package is made for Fedora or openSUSE. Look for a .deb, an AppImage or a Flatpak of the app, or try:  app search NAME")
    if small.endswith((".run", ".sh", ".bin")):
        raise Problem(f"This is an installer that runs by itself. If you trust where it comes from:  bash '{path}'")
    if small.endswith((".apk", ".aab")):
        raise Problem("This is an Android app. MaxOS can't run those.")
    if small.endswith((".dmg", ".pkg")):
        raise Problem("This is an app for macOS. MaxOS can't run those.")
    if small.endswith((".msix", ".appx", ".msixbundle", ".appxbundle")):
        raise Problem("This is a Microsoft Store package. Look for the .exe or .msi of the program instead.")
    raise Problem(f"MaxOS does not know how to install {os.path.basename(path)}. It takes .deb, .AppImage, .flatpakref, .exe and .msi files.")


def from_address(address, tell):
    name = os.path.basename(urllib.parse.urlparse(address).path) or "download"
    path = download(address, f"{CACHE}/{name}", tell, None, 0, 0.5)
    return {**from_file(path), "address": address, "temporary": True}


def find(name, only=None):
    """The app that somebody means, and the same app from other sources. ([], similar) when unsure."""
    known = KNOWN.get(name.lower())
    from concurrent.futures import ThreadPoolExecutor
    hits, trouble = [], []
    if known and (not only or known.startswith(only + ":")):
        source, _, exact = known.partition(":")
        hits += SOURCES["system"].show([exact]) if source == "system" else [{"source": source, "id": exact, "name": name if name.islower() is False else name.title(), "sure": True}]

    def one(source):
        try:
            return SOURCES[source].find(name)
        except Problem as problem:
            trouble.append(str(problem))
            return []
    names = [s for s in ("system", "flatpak") if (not only or s == only) and all(h["source"] != s for h in hits)]
    with ThreadPoolExecutor(2) as pool:
        hits += [h for part in pool.map(one, names) for h in part]
    if only == "windows" or not only and not hits:
        hits += one("windows")  # last, because an app made for Linux is the better one
    return hits, trouble


def search(word, only=None, limit=8, tell=None):
    """Everything with that word, from all sources at once. tell() gets what is there after each source."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    names = [s for s in ("system", "flatpak", "windows") if not only or s == only]
    found, trouble = {}, []

    def one(source):
        try:
            if source == "system" and not SOURCES[source].ready():
                # A new MaxOS comes without the list of Debian's apps, because it would be out of date
                SOURCES[source].refresh(lambda part, text: None)
            return source, SOURCES[source].search(word, limit)
        except Problem as problem:
            trouble.append(f"{TITLES[source]}: {problem}")
            return source, []
    with ThreadPoolExecutor(3) as pool:
        for job in as_completed([pool.submit(one, name) for name in names]):
            source, rows = job.result()
            found[source] = rows
            if tell and len(found) < len(names):
                tell(found)
    return found, trouble


# ---------------------------------------------------------------- What the App Store shows

KINDS = {"games": "game", "internet": "network", "office": "office", "pictures": "graphics", "media": "audiovideo", "develop": "development", "learn": "education", "science": "science", "tools": "utility", "system": "system", "health": "healthfitness"}
LISTS = {"popular": "popular", "trending": "trending", "new": "recently-added"}
FRESH = 6 * 3600


def kept(name, load, fresh=FRESH):
    """What load() gives, from the last hours if possible, and older than that without internet."""
    path = f"{CACHE}/browse-{name}.json"
    try:
        age = time.time() - os.stat(path).st_mtime
        with open(path, encoding="utf-8") as f:
            old = json.load(f)
    except (OSError, ValueError):
        age, old = fresh, None
    if old is not None and 0 <= age < fresh:
        return old
    try:
        new = load()
    except Problem:
        if old is None:
            raise
        return old
    os.makedirs(CACHE, exist_ok=True)
    part = f"{path}.{os.getpid()}"
    with open(part, "w", encoding="utf-8") as f:
        json.dump(new, f, ensure_ascii=False)
    os.replace(part, path)
    return new


def browse(what, limit=60):
    """The apps of one kind or of one list, the most used first; "front" is the first page of the store."""
    from concurrent.futures import ThreadPoolExecutor
    flathub = SOURCES["flatpak"]

    def rows(address, count):
        return [flathub.row(h) for h in json.loads(web(f"{FLATHUB}collection/{address}{'&' if '?' in address else '?'}per_page={count}&page=1"))["hits"]]

    def pick(name):
        try:
            app = flathub.info(name)
        except Problem:
            return None
        return {k: app.get(k) for k in ("source", "id", "name", "summary", "icon", "developer", "color", "screenshots")} if app["icon"] and app["screenshots"] else None

    def front():
        with ThreadPoolExecutor(8) as pool:
            lists = {name: pool.submit(rows, address, 24) for name, address in LISTS.items()}
            week = []  # the page works without them
            for back in (0, 7):  # early in a week, nobody at Flathub may have chosen the new ones yet
                day = time.strftime("%Y-%m-%d", time.localtime(time.time() - back * 86400))
                try:
                    week = [a["app_id"] for a in json.loads(web(f"{FLATHUB}app-picks/apps-of-the-week/{day}"))["apps"]]
                except (Problem, KeyError, ValueError):
                    break
                if week:
                    break
            picks = [p for p in pool.map(pick, week[:5]) if p]
            return {**{name: part.result() for name, part in lists.items()}, "picks": picks}
    if what == "front":
        found = kept("front", front)
        lists = [found[name] for name in LISTS]
    elif what in LISTS or what in KINDS:
        found = kept(what, lambda: rows(LISTS.get(what) or f"category/{KINDS[what]}?sort_by=installs_last_month", limit))
        lists = [found]
    else:
        raise Problem(f"There is no list called {what}.")
    have = {a["id"] for a in flathub.list()}
    for row in (r for part in lists for r in part):
        row["installed"] = row["id"] in have
    return found


def home(address):
    """The part of a web address that tells whose it is, to see whether two sources mean the same app."""
    url = urllib.parse.urlparse(address.lower())
    host = ".".join((url.hostname or "").split(".")[-2:])
    if host in ("github.com", "gitlab.com", "sourceforge.net", "codeberg.org", "launchpad.net", "sr.ht"):
        return host + "/" + url.path.strip("/").removeprefix("projects/").split("/")[0]
    if host in ("github.io", "gitlab.io", "readthedocs.io", "co.uk", "wordpress.com"):
        return ".".join((url.hostname or "").split(".")[-3:])
    return host


def names_of(row):
    """What an app may be called in another source"""
    names = {row["name"]} | ({row["id"]} if row["source"] == "system" else {row["id"].split(".")[-1], "-".join(row["id"].split(".")[-2:])})
    names |= {KNOWN[n.lower()].partition(":")[2] for n in list(names) if n.lower() in KNOWN}
    return {n for n in names if plain(n)}


def same(a, b):
    if a.get("shell") or b.get("shell"):  # 7zip for the terminal is not the 7-Zip with a window
        return False
    ours, theirs = home(a.get("homepage") or ""), home(b.get("homepage") or "")
    return bool(ours) and ours == theirs and bool({plain(n) for n in names_of(a)} & {plain(n) for n in names_of(b)})


def twins(app):
    """The same app from the other Linux sources."""
    found = []
    if app["source"] != "system":
        if not SOURCES["system"].ready():  # a new MaxOS comes without the list of Debian's apps
            try:
                SOURCES["system"].refresh(lambda part, text: None)
            except Problem:
                pass
        names = {n.lower().replace(" ", glue) for n in names_of(app) for glue in ("", "-")}
        found += [r for r in SOURCES["system"].show(sorted(names)) if same(app, r)][:1]
    if app["source"] != "flatpak":
        try:
            near = [r for r in SOURCES["flatpak"].search(app["name"], 6) if {plain(n) for n in names_of(r)} & {plain(n) for n in names_of(app)}]
            found += [r for r in (SOURCES["flatpak"].info(r["id"]) for r in near[:2]) if same(app, r)][:1]
        except Problem:
            pass  # without internet there is only the first source
    return found


def tidy(text):
    """A description with nothing in it but paragraphs, lists and emphasis"""
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>|<!--.*?-->", "", text or "")
    text = re.sub(r"<(?!/?(p|ul|ol|li|em|i|b|strong|code)>)[^>]*>", "", text)
    return re.sub(r"\s+", " ", text).strip()


def allowed(row):
    """What an app may use, in plain words: (icon, text, whether that is a lot)"""
    if row["source"] != "flatpak":
        return [("ui:computer", "Like all programs that are installed directly, it can use the files and devices that you can use.", False)]
    may = row.get("permissions") or {}
    files, out = [f.split(":")[0] for f in may.get("filesystems", [])], []
    write = {f.split(":")[0]: not f.endswith(":ro") for f in may.get("filesystems", [])}
    if "network" in may.get("shared", []):
        out.append(("ui:globe", "Use the internet", False))
    if "host" in files:
        out.append(("ui:folder-open", "Read and change all your files" if write["host"] else "Read all your files", True))
    elif "home" in files or "~" in files:
        out.append(("ui:folder-open", "Read and change the files in your home folder" if write.get("home", write.get("~")) else "Read the files in your home folder", True))
    else:
        named = {"xdg-download": "Downloads", "xdg-documents": "Documents", "xdg-pictures": "Pictures", "xdg-music": "Music", "xdg-videos": "Videos", "xdg-desktop": "Desktop"}
        some = list(dict.fromkeys(named[f.split("/")[0]] for f in files if f.split("/")[0] in named))
        if some:
            out.append(("ui:folder", "Use your folder" + ("s " if len(some) > 1 else " ") + (", ".join(some[:-1]) + " and " if len(some) > 1 else "") + some[-1], False))
        else:
            out.append(("ui:shield-check", "Only open files that you choose for it", False))
    if any(f.split("/")[1:2] in (["media"], ["mnt"], ["run"]) and f in ("/media", "/run/media", "/mnt") for f in files):
        out.append(("ui:drive-usb", "Use USB drives and other disks", False))
    if "pulseaudio" in may.get("sockets", []):
        out.append(("ui:volume-2", "Play and record sound", False))
    if "all" in may.get("devices", []):
        out.append(("ui:gamepad", "Use cameras, game controllers and other devices", False))
    elif "input" in may.get("devices", []):
        out.append(("ui:gamepad", "Use game controllers", False))
    if "session-bus" in may.get("sockets", []) or "system-bus" in may.get("sockets", []):
        out.append(("ui:link", "Control other programs", True))
    if "cups" in may.get("sockets", []):
        out.append(("ui:printer", "Print", False))
    if {"ssh-auth", "gpg-agent"} & set(may.get("sockets", [])):
        out.append(("ui:key", "Use the keys you sign and connect with", True))
    return out


def about(source, name, tell=None):
    """Everything the App Store shows about an app: the app itself and the same one from other sources.
    tell() gets the app as soon as it is known; the other sources and the space they need take longer."""
    from concurrent.futures import ThreadPoolExecutor
    if source == "flatpak":
        app = SOURCES[source].info(name)
    elif source == "system":
        app = next(iter(SOURCES[source].show([name])), None)
    else:
        app = next(iter(SOURCES[source].find(name)), None)
    if not app:
        raise Problem(f"There is no app called {name}.")
    if source == "windows":
        app = {**app, **SOURCES[source].facts(app)}

    def words(row):
        row["may"] = [{"icon": i, "text": t, "much": m} for i, t, m in allowed(row)]
        row["description"] = tidy(row["description"]) if row["source"] == "flatpak" else row.get("description", "")
        row.pop("permissions", None)
        return row

    def cost(row):
        if row["source"] == "system":
            row["size"], row["needs"] = SOURCES["system"].needs(row["id"]) if not row["installed"] else (0, 0)
        elif row["source"] == "flatpak":
            row["shared"], more = SOURCES["flatpak"].shared(row["runtime"]) if not row["installed"] else (0, 0)
            row["needs"] = more + row["installed_size"]
        return row
    words(app)
    if tell:
        tell([dict(app)])
    with ThreadPoolExecutor(3) as pool:
        first = pool.submit(cost, app)
        rows = [cost(words(r)) for r in twins(app)] + [first.result()]
    nice = next((r["name"] for r in rows if r["name"] != r["id"]), "")
    for row in rows:  # Debian only knows the name of the package
        if row["name"] == row["id"] and nice:
            row["name"] = nice
    return sorted(rows, key=lambda r: ("system", "flatpak", "appimage", "windows").index(r["source"]))


def look(word, only=None, tell=None):
    """A search in all sources with one entry per app. The same app from another source goes into "others".
    tell() gets what is there so far whenever a source has answered, marked with "more"."""
    from concurrent.futures import ThreadPoolExecutor
    source, _, exact = KNOWN.get(word.lower(), "").partition(":")
    note = INSTEAD.get(word.lower(), "")

    def newest(rows):  # winget has an entry for every generation of some programs
        best = {}
        for row in rows:
            if row["name"] not in best or numbers(row["version"]) > numbers(best[row["name"]]["version"]):
                best[row["name"]] = row
        return list(best.values())

    def so_far(found):
        if any(found.values()):
            tell({"apps": found.get("flatpak", []), "system": found.get("system", []), "windows": newest(found.get("windows", [])), "note": note, "trouble": [], "more": True})
    with ThreadPoolExecutor(2) as pool:
        # "office" means LibreOffice
        meant = pool.submit(search, exact, only, 3) if source == "system" and exact != word.lower() and only != "windows" else None
        found, trouble = search(word, only, 20, None if meant or not tell else so_far)
        extra = meant.result()[0] if meant else {}

    def rows(name):
        return list({r["id"]: r for r in extra.get(name, []) + found.get(name, [])}.values())
    linux, debian, windows = rows("flatpak"), rows("system"), found.get("windows", [])
    pairs = [(r, d) for r in linux for d in debian if {plain(n) for n in names_of(r)} & {plain(n) for n in names_of(d)}]
    if tell and linux and pairs:
        twice = [d["id"] for r, d in pairs]
        tell({"apps": linux, "system": [d for d in debian if d["id"] not in twice], "windows": newest(windows), "note": note, "trouble": trouble, "more": True})

    def check(pair):
        try:
            return pair if same({**pair[0], **SOURCES["flatpak"].info(pair[0]["id"])}, pair[1]) else None
        except Problem:
            return None
    with ThreadPoolExecutor(6) as pool:
        for pair in filter(None, pool.map(check, pairs[:6])):
            if pair[1] in debian:
                debian.remove(pair[1])
                pair[0].update(others=[pair[1]], installed=pair[0]["installed"] or pair[1]["installed"])
    if source:  # what was meant comes first
        linux.sort(key=lambda r: exact not in [r["id"], *(o["id"] for o in r.get("others", []))])
        debian.sort(key=lambda r: r["id"] != exact)
    return {"apps": linux, "system": debian, "windows": newest(windows), "note": note, "trouble": trouble}


def windows_busy():
    """Whether a Windows program is running. The ones that only serve others don't count."""
    quiet_ones = ("services.exe", "winedevice.exe", "explorer.exe", "plugplay.exe", "svchost.exe", "rpcss.exe", "conhost.exe", "start.exe", "tabtip.exe", "wineboot.exe")
    for path in glob.glob("/proc/[0-9]*/cmdline"):
        try:
            if os.stat(path).st_uid != os.getuid():
                continue
            with open(path, "rb") as f:
                name = f.read(4000).split(b"\0")[0].decode(errors="replace").replace("\\", "/").rsplit("/", 1)[-1].lower()
        except OSError:
            continue
        if name.endswith(".exe") and name not in quiet_ones:
            return True
    return False


def update_quietly():
    """Everything that belongs to this person alone, while nobody looks. maxos-update starts it once a day."""
    path = (os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")) + "/maxos/app-updates.json"
    try:
        with open(path, encoding="utf-8") as f:
            known = json.load(f)
    except (OSError, ValueError):
        known = {"history": [], "failed": {}}
    for kind, source in SOURCES.items():
        if kind == "system" or kind == "windows" and windows_busy():
            continue
        try:
            rows = source.updates("--user") if kind == "flatpak" else source.updates()
        except (Problem, OSError, ValueError):
            continue
        for row in rows:
            name = f"{kind} {row['id']} {row.get('version', '')}"
            if known["failed"].get(name, 0) > time.time() - 7 * 86400:
                continue
            before = next((a.get("version", "") for a in source.list() if a["id"] == row["id"] or a.get("winget") == row["id"]), "")
            try:
                source.update([row], lambda *_: None)
            except (Problem, OSError) as problem:
                known["failed"][name] = int(time.time())
                print(f"{row['name']}: {problem}", file=sys.stderr)
                continue
            known["history"].insert(0, {"time": int(time.time()), "result": "installed", "kind": kind, "packages": [{"name": row["id"], "title": row["name"], "old": before, "new": row.get("version", ""), "security": False}]})
            del known["history"][100:]
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".new", "w", encoding="utf-8") as f:
                json.dump(known, f, ensure_ascii=False)
            os.replace(path + ".new", path)


def installed(name=None):
    """What is installed, or the entries that fit a name or an id."""
    everything = [a for s in SOURCES.values() for a in s.list()]
    if name is None:
        return everything
    if name.startswith("windows-"):  # an entry of the Start menu, which the desktop and the store use
        entry = SOURCES["windows"].entry(name)
        if entry and not entry.get("X-MaxOS-Windows"):
            raise Problem(f"{entry.get('Name', name)} came without an uninstaller. Delete its folder to remove it:  {entry.get('X-MaxOS-Folder') or entry.get('X-MaxOS-Program', '')}")
        return [a for a in everything if a["source"] == "windows" and entry and entry["X-MaxOS-Windows"] in (a["id"], a.get("key"), a.get("winget"))]
    wanted = plain(name)
    exact = [a for a in everything if name in (a["id"], a["name"])]
    if exact:
        return exact
    same = [a for a in everything if wanted in (plain(a["id"]), plain(a["name"]), plain(a["id"].split(".")[-1]))]
    if same:
        return same
    system = SOURCES["system"]
    package = system.owner(name) or (name if system.versions([name]) else "")
    known = KNOWN.get(name.lower(), "").partition(":")[2]
    if not package and known and system.versions([known]):
        package = known
    if package:
        return [{"source": "system", "id": package, "name": system.title(package), "installed": True}]
    return [a for a in everything if known and a["id"] == known]


def person():
    return pwd.getpwuid(os.getuid()).pw_name


def history(name):
    """Older logs, for "app list --history"."""
    try:
        with (gzip.open(name, "rt") if name.endswith(".gz") else open(name, encoding="utf-8")) as f:
            return f.read()
    except OSError:
        return ""


if __name__ == "__main__":
    sys.exit("This is a part of the app command.")
