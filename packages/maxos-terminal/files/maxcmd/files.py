# SPDX-License-Identifier: GPL-3.0-or-later
"""The commands inside the Command Prompt, and the ones that work on files."""
import os
import re
import shutil
import stat
import sys
import time

import maxos_paths as paths
from maxcmd.shell import Bad, Exit, Goto, Leave, Names, Parser, as_shown, err, fail, lines_of, matches, move_to, number, out, split, switches, wild

NOT_FOUND = "The system cannot find the file specified."
NO_PATH = "The system cannot find the path specified."
SYNTAX = "The syntax of the command is incorrect."
DENIED = "Access is denied."


def commas(n):
    return f"{n:,}"


def why(problem):
    """What Windows says about a problem with a file."""
    if isinstance(problem, FileNotFoundError):
        return NOT_FOUND
    if isinstance(problem, NotADirectoryError):
        return "The directory name is invalid."
    if isinstance(problem, PermissionError):
        return DENIED
    if getattr(problem, "errno", 0) == 39:
        return "The directory is not empty."
    if getattr(problem, "errno", 0) == 28:
        return "There is not enough space on the disk."
    return problem.strerror or str(problem)


def real(name):
    return paths.reachable(paths.to_unix(name))


def key(prompt="", choices=None):
    """Waits for one key."""
    if prompt:
        out(prompt)
    try:
        import termios
        import tty
        with open("/dev/tty", "rb", buffering=0) as tty_file:
            if not os.isatty(0):
                raise OSError
            old = termios.tcgetattr(tty_file)
            try:
                tty.setcbreak(tty_file)
                return tty_file.read(1).decode("latin-1")
            finally:
                termios.tcsetattr(tty_file, termios.TCSADRAIN, old)
    except (OSError, ImportError):
        return os.read(0, 1).decode("latin-1")


def ask(question, choices="YN"):
    """A question with the answers Windows offers."""
    while True:
        out(question)
        line = b""
        while not line.endswith(b"\n"):
            sign = os.read(0, 1)
            if not sign:
                break
            line += sign
        answer = line.decode("utf-8", "replace").strip()[:1].upper()
        if answer and answer in choices:
            return answer
        if not line:
            return "N"


def attributes(path, info=None):
    """R H S A as Windows sees them. Hidden files start with a dot here."""
    info = info or os.lstat(path)
    found = set()
    name = os.path.basename(path)
    if not stat.S_ISLNK(info.st_mode) and not (info.st_mode & 0o222 and os.access(path, os.W_OK)):
        found.add("R")
    if name.startswith(".") and name not in (".", ".."):
        found.add("H")
    if stat.S_ISDIR(info.st_mode):
        found.add("D")
    if stat.S_ISLNK(info.st_mode):
        found.add("L")
    try:
        marks = os.getxattr(path, "user.DOS.attributes", follow_symlinks=False).decode()
        found.update(m for m in marks if m in "HSI")
        if "a" in marks:
            return found
    except OSError:
        pass
    if stat.S_ISREG(info.st_mode):
        found.add("A")
    return found


# ---------------------------------------------------------------- dir

def volume(path="."):
    """(drive letter, name, serial number, free bytes)"""
    shown = paths.to_windows(path)
    letter = shown[:1].upper() if shown[1:2] == ":" else ""
    try:
        space = os.statvfs(path)
        free, serial = space.f_bavail * space.f_frsize, space.f_fsid & 0xFFFFFFFF
    except OSError:
        free = serial = 0
    label = "MaxOS" if letter in ("C", "Z", "") else os.path.basename(paths.drives().get(letter, "")) or "Drive"
    return letter, label, f"{serial >> 16:04X}-{serial & 0xFFFF:04X}", free


def folder_error(name):
    return fail("File Not Found" if name else NO_PATH)


def cmd_dir(shell, text):
    found, names = switches((shell.names.get("DIRCMD") or "") + " " + text)
    if "?" in found:
        return help_text("dir")
    names = names or ["."]
    bare, wide, columns, low, pause = "B" in found, "W" in found, "D" in found and "D" != found.get("A"), "L" in found, "P" in found
    show = found.get("A")
    order = found.get("O", "") if "O" in found else "N" if "S" not in found or True else ""
    order = order or "GN"
    if "O" not in found:
        order = "N"
    lines, total, code = [], [0, 0, 0], 0

    def wanted(marks):
        if show is None:
            return not marks & {"H", "S"}
        ok, minus = True, False
        for sign in show.upper():
            if sign == "-":
                minus = True
                continue
            ok &= (sign in marks) != minus
            minus = False
        return ok

    def collect(folder, fits):
        entries = []
        try:
            listing = os.listdir(folder or ".")
        except OSError as problem:
            if isinstance(problem, PermissionError):
                err(DENIED + "\n")
            return None
        for name in [".", "..", *listing]:
            full = os.path.join(folder, name)
            if name in (".", ".."):
                if not fits(".") or os.path.abspath(folder or ".") == "/" or fits is not everything and not fits("x.y"):
                    continue
                if show and "D" not in show.upper().replace("-D", ""):
                    continue
            elif not fits(name):
                continue
            try:
                info = os.lstat(full)
                target = os.stat(full) if stat.S_ISLNK(info.st_mode) else info
            except OSError:
                target = info = os.lstat(full) if os.path.lexists(full) else None
                if info is None:
                    continue
            marks = attributes(full, info) if name not in (".", "..") else {"D"}
            if stat.S_ISDIR(target.st_mode):
                marks.add("D")
            if wanted(marks):
                entries.append((name, target, marks))

        def rank(entry):
            name, info, marks = entry
            dots = 0 if name in (".", "..") else 1
            keys, minus = [], False
            for sign in order.upper():
                if sign in "-:":
                    minus = sign == "-"
                    continue
                value = {"N": Word(name), "E": Word(name.rpartition(".")[2] if "." in name else ""), "S": info.st_size, "D": info.st_mtime, "G": 0 if "D" in marks else 1}.get(sign, 0)
                keys.append(Turned(value) if minus else value)
                minus = False
            return (dots, *keys, Word(name))
        entries.sort(key=rank)
        return entries

    def heading(folder):
        lines.append(f" Directory of {paths.to_windows(folder or '.')}\n")

    def listing(folder, entries, first):
        files, folders, size = 0, 0, 0
        shown = []
        for name, info, marks in entries:
            is_folder = "D" in marks
            if is_folder:
                folders += 1
            else:
                files += 1
                size += info.st_size
            text = name.lower() if low else name
            if bare:
                if name not in (".", ".."):
                    lines.append(paths.to_windows(os.path.join(folder or ".", name)) if "S" in found else text)
                continue
            if wide or columns:
                shown.append(f"[{text}]" if is_folder else text)
                continue
            when = time.localtime(info.st_ctime if found.get("T", "").upper() == "C" else info.st_atime if found.get("T", "").upper() == "A" else info.st_mtime)
            what = ("<SYMLINKD>" if "L" in marks else "<DIR>").ljust(14) + " " if is_folder else ("<SYMLINK>".ljust(15) if "L" in marks else (commas(info.st_size) if found.get("C") != "-" and "-C" not in found.get("all", []) else str(info.st_size)).rjust(17)[-17:])
            owner = ""
            if "Q" in found:
                owner = owner_name(info).ljust(23)
            if is_folder:
                lines.append(f"{time.strftime('%m/%d/%Y  %I:%M %p', when)}    {what}{owner}{text}{link_target(os.path.join(folder, name), marks)}")
            else:
                lines.append(f"{time.strftime('%m/%d/%Y  %I:%M %p', when)} {what.rjust(17) if 'L' not in marks else '   ' + what[:14]} {owner}{text}{link_target(os.path.join(folder, name), marks)}")
        if shown:
            room = shutil.get_terminal_size((80, 25)).columns
            width = max(map(len, shown)) + 2
            across = max(1, room // width)
            if columns:
                down = -(-len(shown) // across)
                rows = [shown[r::down] for r in range(down)]
            else:
                rows = [shown[i:i + across] for i in range(0, len(shown), across)]
            lines.extend("".join(w.ljust(width) for w in row).rstrip() if not wide else "".join(w.ljust(width) for w in row) for row in rows)
        if not bare:
            lines.append(f"{files:16,} File(s) {commas(size).rjust(14)} bytes")
        total[0] += files
        total[1] += folders
        total[2] += size
        return folders

    everything = wild("*").match
    drive = None
    for name in names:
        path = real(name)
        if os.path.isdir(path) and not any(s in name for s in "*?"):
            folder, pattern = path, None
        else:
            folder, pattern = os.path.split(path)
            folder = folder or "."
            if not os.path.isdir(folder):
                if not bare:
                    head(lines, os.path.dirname(folder) or "/")
                    out("\n".join(lines) + "\n\n")
                    lines.clear()
                return fail(NO_PATH if bare else "File Not Found")
        fits = everything if pattern is None else wild(pattern).match
        letter = paths.to_windows(folder)[:2]
        if not bare and letter != drive:
            head(lines, folder)
            drive = letter
        shown = False
        folders_here = 0
        places = [folder]
        if "S" in found:
            places = []
            for top, inside, _ in os.walk(folder):
                inside[:] = sorted((d for d in inside if show is not None or not d.startswith(".")), key=str.lower)
                places.append(top)
        for place in places:
            entries = collect(place, fits)
            if not entries:
                continue
            shown = True
            if not bare:
                lines.append("")
                heading(place)
            folders_here = listing(place, entries, not shown)
        if not shown:
            if not bare:
                lines.append("")
                if "S" not in found:
                    heading(folder)
            flush(lines, pause)
            code = fail("File Not Found")
            continue
        if not bare:
            if "S" in found:
                lines.append("")
                lines.append("     Total Files Listed:")
                lines.append(f"{total[0]:16,} File(s) {commas(total[2]).rjust(14)} bytes")
            lines.append(f"{total[1] if 'S' in found else folders_here:16,} Dir(s) {commas(volume(folder)[3]).rjust(15)} bytes free")
    flush(lines, pause)
    return code


class Word(str):
    """Sorts like Windows: without upper and lower case."""

    def __lt__(self, other):
        return self.lower() < other.lower()

    def __gt__(self, other):
        return self.lower() > other.lower()


class Turned:
    def __init__(self, value):
        self.value = value

    def __lt__(self, other):
        return other.value < self.value

    def __eq__(self, other):
        return self.value == other.value


def head(lines, folder):
    letter, label, serial, _ = volume(folder)
    lines.append(f" Volume in drive {letter} is {label}")
    lines.append(f" Volume Serial Number is {serial}")


def link_target(path, marks):
    if "L" not in marks:
        return ""
    try:
        return f" [{paths.to_windows(os.path.join(os.path.dirname(path), os.readlink(path)))}]"
    except OSError:
        return ""


def owner_name(info):
    import pwd
    try:
        return pwd.getpwuid(info.st_uid).pw_name
    except KeyError:
        return str(info.st_uid)


def flush(lines, pause=False):
    if pause and os.isatty(1):
        room = shutil.get_terminal_size((80, 25)).lines - 1
        for at in range(0, len(lines), room):
            out("\n".join(lines[at:at + room]) + "\n")
            if at + room < len(lines):
                key("Press any key to continue . . . ")
                out("\n")
    elif lines:
        out("\n".join(lines) + "\n")
    lines.clear()


# ---------------------------------------------------------------- folders

def cmd_cd(shell, text):
    text = text.strip()
    whole = re.match(r"/d\b\s*", text, re.I)
    if whole:
        text = text[whole.end():]
    if text == "/?":
        return help_text("cd")
    text = text.strip('"').rstrip()
    here = os.getcwd()
    if not text:
        out(paths.to_windows(here) + "\n")
        return 0
    if re.fullmatch(r"[A-Za-z]:", text):
        out(shell.previous.get(text.upper(), text.upper() + "\\") + "\n")
        return 0
    if text in ("\\", "/"):
        letter = paths.to_windows(here)[:2]
        target = paths.to_unix(letter + "\\") if letter[1:] == ":" else "/"
    else:
        target = real(re.sub(r"(?<![:\\])\\+$", "", text))
        if text.startswith("\\") and not text.startswith("\\\\"):
            target = paths.to_unix(paths.to_windows(here)[:2] + text)
    if any(s in target for s in "*?"):
        target = next(iter(matches(text, folders=True)), target)
    try:
        os.chdir(target)
    except OSError as problem:
        if target.startswith(paths.DRIVE) and not os.path.isdir(paths.DRIVE):
            return fail("This folder comes with your first Windows program. There is none yet.\nTo install one, double-click its setup file or use  app install --from windows NAME")
        return fail(NO_PATH if isinstance(problem, FileNotFoundError) else why(problem))
    shell.previous[paths.to_windows(here)[:2].upper()] = paths.to_windows(here)
    shell.names["PWD"], shell.names["OLDPWD"] = os.getcwd(), here
    return 0


def cmd_md(shell, text):
    found, names = switches(text) if "/?" in text else ({}, [w for w, _ in split(text, " \t,;=")])
    if "?" in found:
        return help_text("md")
    if not names:
        return fail(SYNTAX)
    code = 0
    for name in names:
        path = real(name)
        if os.path.lexists(path):
            code = fail(f"A subdirectory or file {name} already exists.")
            continue
        try:
            os.makedirs(path)
        except OSError as problem:
            code = fail(why(problem))
    return code


def cmd_rd(shell, text):
    found, names = switches(text)
    if not names:
        return fail(SYNTAX)
    code = 0
    for name in names:
        path = real(name)
        if not os.path.lexists(path):
            code = fail(NOT_FOUND, 2)
            continue
        if not os.path.isdir(path):
            code = fail("The directory name is invalid.", 267)
            continue
        try:
            if os.path.islink(path):
                os.unlink(path)
            elif "S" in found:
                if "Q" not in found and ask(f"{name}, Are you sure (Y/N)? ") != "Y":
                    continue
                refuse_important(path)
                shutil.rmtree(path)
            else:
                os.rmdir(path)
        except OSError as problem:
            code = fail(why(problem), 145 if getattr(problem, "errno", 0) == 39 else 1)
    return code


def refuse_important(path):
    full = os.path.realpath(path)
    if full in ("/", "/home", "/usr", "/etc", "/boot", "/var", "/bin", "/lib", os.path.realpath(paths.HOME)) or os.path.realpath(os.getcwd()).startswith(full + "/") or os.path.realpath(os.getcwd()) == full:
        raise PermissionError(13, "The process cannot access the file because it is being used by another process.")


def cmd_pushd(shell, text):
    name = text.strip().strip('"')
    if not name:
        for folder in reversed(shell.folders):
            out(paths.to_windows(folder) + "\n")
        return 0
    here = os.getcwd()
    code = cmd_cd(shell, " /d " + name)
    if code == 0:
        shell.folders.append(here)
    return code


def cmd_popd(shell, text):
    if shell.folders:
        move_to(shell.folders.pop())
    return 0


# ---------------------------------------------------------------- copying and deleting

def copy_target(target, source):
    """Where a file goes: into a folder, or to a name that can hold *."""
    if os.path.isdir(target):
        return os.path.join(target, os.path.basename(source))
    folder, last = os.path.split(target)
    if any(s in last for s in "*?"):
        last = fit_name(os.path.basename(source), last)
    return os.path.join(folder, last)


def fit_name(name, pattern):
    """REN *.txt *.md: the part before the last dot, and the part after it."""
    stem, dot, ending = name.rpartition(".")
    if not dot:
        stem, ending = name, ""
    new_stem, new_dot, new_ending = pattern.rpartition(".")
    if not new_dot:
        new_stem, new_ending = pattern, ending

    def fill(old, new):
        if "*" in new:
            before, _, after = new.partition("*")
            return before.replace("?", "") + old[len(before):] + after if after.strip("*") or before else old
        return "".join(old[i:i + 1] if s == "?" else s for i, s in enumerate(new))
    left, right = fill(stem, new_stem), fill(ending, new_ending)
    return left + ("." + right if right else "")


def may_replace(shell, found, target, state):
    if not os.path.exists(target) or "Y" in found or state.get("all"):
        return True
    if "-Y" not in found.get("all", []) and (shell.batch or not os.isatty(0)):
        return True
    answer = ask(f"Overwrite {paths.to_windows(target)}? (Yes/No/All): ", "YNA")
    state["all"] = answer == "A"
    return answer in "YA"


def cmd_copy(shell, text):
    found, names = switches(text)
    names = [n for n in names if n]
    joined = re.sub(r"\s*\+\s*", "+", " ".join(names)) if any("+" in n for n in names) else ""
    if joined:
        names = joined.split(" ")
    if not names:
        return fail(SYNTAX)
    target = names[1] if len(names) > 1 else "."
    if len(names) > 2:
        return fail(SYNTAX)
    parts = names[0].split("+")
    sources = []
    for part in parts:
        if part.lower() == "con":
            sources.append("/dev/stdin")
            continue
        path = real(part)
        if os.path.isdir(path):
            some = matches(part.rstrip("\\/") + "\\*", hidden=False)
        else:
            some = matches(part)
        if not some:
            return fail(f"{NOT_FOUND}" if not any(s in part for s in "*?") else part + "\n" + NOT_FOUND, 1)
        sources += some
    nul = target.lower().rstrip(":") == "nul"
    to = "/dev/null" if nul else "/dev/stdout" if target.lower().rstrip(":") == "con" else real(target)
    if target.endswith(("\\", "/")) and not os.path.isdir(to):
        return fail(NO_PATH + f"\n{0:9} file(s) copied.")
    state, done = {}, 0
    many = len(sources) > 1 or any(s in names[0] for s in "*?") or os.path.isdir(real(parts[0]))
    try:
        if len(parts) > 1 or (many and not os.path.isdir(to) and not any(s in target for s in "*?") and not nul):
            data = []
            for source in sources:
                if many or len(parts) > 1:
                    out(as_shown(source, parts[0]) + "\n")
                with open(source, "rb") as f:
                    data.append(f.read())
            if len(parts) > 1 and len(names) < 2:
                to = sources[0]
            if not may_replace(shell, found, to, state):
                out(f"{0:9} file(s) copied.\n")
                return 0
            with open(to, "wb") as f:
                f.write(b"".join(data))
            done = 1
        else:
            for source in sources:
                goal = copy_target(to, source) if not nul else to
                if many:
                    out(as_shown(source, names[0] if not os.path.isdir(real(names[0])) else names[0].rstrip("\\") + "\\") + "\n")
                if os.path.exists(goal) and os.path.exists(source) and os.path.samefile(source, goal):
                    out("The file cannot be copied onto itself.\n")
                    out(f"{done:9} file(s) copied.\n")
                    return 1
                if not may_replace(shell, found, goal, state):
                    continue
                if source == "/dev/stdin":
                    with open(goal, "wb") as f:
                        f.write(sys.stdin.buffer.read())
                else:
                    shutil.copyfile(source, goal)
                    if not nul and not goal.startswith("/dev/"):
                        shutil.copystat(source, goal)
                done += 1
    except OSError as problem:
        err((NO_PATH if isinstance(problem, FileNotFoundError) else why(problem)) + "\n")
        out(f"{done:9} file(s) copied.\n")
        return 1
    out(f"{done:9} file(s) copied.\n")
    return 0


def cmd_move(shell, text):
    found, names = switches(text)
    if len(names) not in (1, 2):
        return fail(SYNTAX)
    source, target = names[0], names[1] if len(names) > 1 else "."
    folder = real(source)
    if os.path.isdir(folder) and not any(s in source for s in "*?"):
        sources, what = [folder], "dir(s)"
    else:
        sources, what = matches(source), "file(s)"
    if not sources:
        return fail(NOT_FOUND)
    to, state, done = real(target), {}, 0
    many = any(s in source for s in "*?")
    try:
        for path in sources:
            goal = copy_target(to, path)
            if what == "file(s)" and not (os.path.exists(goal) and os.path.samefile(path, goal)) and not may_replace(shell, found, goal, state):
                continue
            if many:
                out(as_shown(path, source) + "\n")
            shutil.move(path, goal)
            done += 1
    except (OSError, shutil.Error) as problem:
        err((NO_PATH if isinstance(problem, FileNotFoundError) else why(problem) if isinstance(problem, OSError) else str(problem)) + "\n")
        out(f"{done:9} {what} moved.\n")
        return 1
    out(f"{done:9} {what} moved.\n")
    return 0


def cmd_del(shell, text):
    found, names = switches(text)
    if not names:
        return fail(SYNTAX)
    code = 0
    for name in names:
        path = real(name)
        pattern = name
        if os.path.isdir(path) and not any(s in name for s in "*?"):
            pattern = name.rstrip("\\/") + "\\*"
        if pattern.endswith("*") and os.path.basename(pattern.replace("\\", "/")) in ("*", "*.*") and "Q" not in found and not shell.batch and os.isatty(0):
            if ask(f"{paths.to_windows(os.path.dirname(real(pattern)) or '.')}\\*, Are you sure (Y/N)? ") != "Y":
                continue
        some = matches(pattern)
        if "S" in found:
            folder, last = os.path.split(real(pattern))
            fits = wild(last).match
            some = [os.path.join(top, f) for top, _, files in os.walk(folder or ".") for f in sorted(files, key=str.lower) if fits(f)]
        if not some:
            code = 1 if os.path.isdir(os.path.dirname(path) or ".") else code
            if "S" not in found and not any(s in name for s in "*?"):
                fail(f"Could Not Find {paths.to_windows(path)}")
            elif not any(s in name for s in "*?"):
                fail(f"Could Not Find {paths.to_windows(path)}")
            code = 0 if any(s in name for s in "*?") else 0
            continue
        for file in some:
            marks = attributes(file)
            if "A" in found and found["A"] and not all((m in marks) != minus for m, minus in signs(found["A"])):
                continue
            if "P" in found and ask(f"{paths.to_windows(file)}, Delete (Y/N)? ") != "Y":
                continue
            if "R" in marks and "F" not in found:
                fail(paths.to_windows(file) + "\n" + DENIED)
                continue
            try:
                os.unlink(file)
                if "S" in found:
                    out(f"Deleted file - {paths.to_windows(file)}\n")
            except OSError as problem:
                fail(paths.to_windows(file) + "\n" + why(problem))
    return code


def signs(text):
    minus = False
    for sign in text.upper():
        if sign == "-":
            minus = True
        elif sign != ":":
            yield sign, minus
            minus = False


def cmd_ren(shell, text):
    names = [w for w, _ in split(text)]
    if len(names) != 2 or any(s in names[1] for s in "\\/:"):
        return fail(SYNTAX)
    some = matches(names[0], everything=not any(s in names[0] for s in "*?"))
    if not some:
        return fail(NOT_FOUND)
    code = 0
    for path in some:
        new = os.path.join(os.path.dirname(path), fit_name(os.path.basename(path), names[1]) if any(s in names[1] for s in "*?") else names[1])
        if os.path.lexists(new) and not os.path.samefile(path, new):
            code = fail("A duplicate file name exists, or the file\ncannot be found.")
            continue
        try:
            os.rename(path, new)
        except OSError as problem:
            code = fail(why(problem))
    return code


def cmd_mklink(shell, text):
    found, names = switches(text)
    if len(names) != 2:
        return fail(SYNTAX)
    link, target = real(names[0]), names[1]
    to = paths.to_unix(target) if paths.is_windows(target) and re.match(r"[A-Za-z]:", target) else target.replace("\\", "/")
    try:
        if "H" in found:
            os.link(real(target), link)
            out(f"Hardlink created for {names[0]} <<===>> {names[1]}\n")
        else:
            os.symlink(to, link)
            out(f"{'Junction' if 'J' in found else 'symbolic link'} created for {names[0]} <<===>> {names[1]}\n")
    except FileExistsError:
        return fail("Cannot create a file when that file already exists.")
    except OSError as problem:
        return fail(why(problem))
    return 0


def cmd_type(shell, text):
    words = split(text)
    if not words:
        return fail(SYNTAX)
    code, some = 0, []
    for word, _ in words:
        found = matches(word)
        if os.path.isdir(real(word)):
            code = fail(DENIED)
        elif not found:
            code = fail(f"{NOT_FOUND}" if len(words) == 1 else f"{NOT_FOUND}\nError occurred while processing: {word}.")
        some += [(f, word) for f in found]
    for path, word in some:
        if len(some) > 1 or len(words) > 1:
            err(f"\n{as_shown(path, word)}\n\n\n")
        try:
            with open(path, "rb") as f:
                while data := f.read(1 << 20):
                    if data[:2] == b"\xff\xfe":
                        out((data + f.read()).decode("utf-16"))
                        break
                    os.write(1, data)
        except OSError as problem:
            code = fail(why(problem))
    return code


def tree_files(source, fits, inside=True, empty=False):
    """(folder relative to the source, files) below a folder."""
    for top, folders, files in os.walk(source):
        folders.sort(key=str.lower)
        if not inside:
            folders.clear()
        yield os.path.relpath(top, source), [f for f in sorted(files, key=str.lower) if fits(f)]


def tool_xcopy(shell, text):
    found, names = switches(text)
    if not names:
        return fail("Invalid number of parameters\n0 File(s) copied", 4)
    source = real(names[0])
    target = names[1] if len(names) > 1 else "."
    fits = wild("*").match
    if not os.path.isdir(source):
        source, last = os.path.split(source)
        source = source or "."
        fits = wild(last).match
        if not matches(names[0]):
            err(f"File not found - {os.path.basename(paths.to_unix(names[0]))}\n")
            out("0 File(s) copied\n")
            return 4
    to = real(target)
    single = not os.path.isdir(real(names[0])) and not any(s in names[0] for s in "*?")
    if not os.path.exists(to) and single and "I" not in found and not target.endswith("\\"):
        kind = ask(f"Does {target} specify a file name\nor directory name on the target\n(F = file, D = directory)? ", "FD") if os.isatty(0) else "F"
        if kind == "F":
            if "L" not in found:
                os.makedirs(os.path.dirname(to) or ".", exist_ok=True)
                shutil.copy2(matches(names[0])[0], to)
            if "Q" not in found:
                out(names[0] + "\n")
            out("1 File(s) copied\n")
            return 0
    done, state = 0, {}
    since = None
    if found.get("D"):
        since = time.mktime(time.strptime(found["D"], "%m-%d-%Y"))
    try:
        for folder, files in tree_files(source, fits, "S" in found or "E" in found):
            if not files and "E" not in found:
                continue
            goal_folder = os.path.normpath(os.path.join(to, folder))
            if "L" not in found:
                os.makedirs(goal_folder, exist_ok=True)
            if "T" in found:
                continue
            for file in files:
                path, goal = os.path.join(source, folder, file) if folder != "." else os.path.join(source, file), os.path.join(goal_folder, file)
                if os.path.basename(path).startswith(".") and "H" not in found:
                    continue
                if "D" in found and os.path.exists(goal) and os.stat(path).st_mtime <= os.stat(goal).st_mtime:
                    continue
                if since and os.stat(path).st_mtime < since:
                    continue
                if "U" in found and not os.path.exists(goal):
                    continue
                if not may_replace(shell, found, goal, state):
                    continue
                if "Q" not in found:
                    head_part = names[0].rstrip("\\/") if os.path.isdir(real(names[0])) else re.match(r"(.*[\\/:])?", names[0], re.S)[0].rstrip("\\/")
                    inner = "" if folder == "." else folder.replace("/", "\\") + "\\"
                    out((head_part + "\\" if head_part else "") + inner + file + "\n")
                if "L" not in found:
                    shutil.copy2(path, goal)
                done += 1
    except OSError as problem:
        err(why(problem) + "\n")
        out(f"{done} File(s) copied\n")
        return 4
    out(f"{done} File(s) copied\n")
    return 0


def tool_robocopy(shell, text):
    words = [w for w, _ in split(text)]
    options = [w[1:].upper() for w in words if w.startswith("/")]
    names = [w for w in words if not w.startswith("/")]
    if len(names) < 2:
        return fail("ERROR : Invalid Parameter\n\nUsage: ROBOCOPY source destination [file [file]...] [options]", 16)
    source, to, patterns = real(names[0]), real(names[1]), names[2:]
    except_files = except_folders = ()
    clean, at = [], 0
    while at < len(patterns):
        clean.append(patterns[at])
        at += 1
    if "XF" in options or "XD" in options:
        lists, now = {"XF": [], "XD": []}, None
        clean = []
        for w in words[words.index(names[1]) + 1:]:
            if w.startswith("/"):
                now = w[1:].upper() if w[1:].upper() in lists else None
            elif now:
                lists[now].append(w)
            else:
                clean.append(w)
        except_files, except_folders = [wild(p) for p in lists["XF"]], [wild(p) for p in lists["XD"]]
    if not os.path.isdir(source):
        return fail(f"\nERROR 2 (0x00000002) Accessing Source Directory {names[0]}\\\nThe system cannot find the file specified.", 16)
    fits = [wild(p) for p in clean] or [wild("*")]
    mirror = "MIR" in options
    deep, empty, purge = mirror or "E" in options or "S" in options, mirror or "E" in options, mirror or "PURGE" in options
    only_list = "L" in options
    quiet = "NFL" in options
    show_head = "NJH" not in options
    line = "-" * 79
    began = time.time()
    if show_head:
        out(f"\n{line}\n   ROBOCOPY     ::     Robust File Copy for MaxOS\n{line}\n\n  Started : {time.strftime('%A, %B %d, %Y %I:%M:%S %p')}\n   Source : {paths.to_windows(source)}\\\n     Dest : {paths.to_windows(to)}\\\n\n    Files : {' '.join(clean) or '*.*'}\n\n  Options : {' '.join('/' + o for o in options)}\n\n{line}\n\n")
    count = {"Dirs": [0, 0, 0, 0, 0, 0], "Files": [0, 0, 0, 0, 0, 0], "Bytes": [0, 0, 0, 0, 0, 0]}
    for top, folders, files in os.walk(source):
        folders[:] = sorted((f for f in folders if not any(p.match(f) for p in except_folders)), key=str.lower)
        if not deep:
            folders.clear()
        inner = os.path.relpath(top, source)
        goal_folder = os.path.normpath(os.path.join(to, inner))
        chosen = sorted((f for f in files if any(p.match(f) for p in fits) and not any(p.match(f) for p in except_files)), key=str.lower)
        count["Dirs"][0] += 1
        if not chosen and not empty and inner != ".":
            continue
        new = not os.path.isdir(goal_folder)
        count["Dirs"][1 if new else 2] += 1
        if "NDL" not in options:
            out(f"\t{'New Dir ' if new else '        '}{len(chosen):10}\t{paths.to_windows(top)}\\\n")
        if not only_list:
            os.makedirs(goal_folder, exist_ok=True)
        for file in chosen:
            path, goal = os.path.join(top, file), os.path.join(goal_folder, file)
            try:
                info = os.stat(path)
            except OSError:
                continue
            count["Files"][0] += 1
            count["Bytes"][0] += info.st_size
            old = os.stat(goal) if os.path.exists(goal) else None
            if old and old.st_size == info.st_size and abs(old.st_mtime - info.st_mtime) < 2 and "IS" not in options:
                count["Files"][2] += 1
                count["Bytes"][2] += info.st_size
                continue
            kind = "New File  " if not old else "Newer     " if info.st_mtime > old.st_mtime else "Older     "
            if old and info.st_mtime < old.st_mtime and "XO" in options:
                count["Files"][2] += 1
                continue
            if not quiet:
                out(f"\t    {kind}\t\t{info.st_size:8}\t{file}\n")
            try:
                if not only_list:
                    shutil.copy2(path, goal)
                    if "MOV" in options or "MOVE" in options:
                        os.unlink(path)
                count["Files"][1] += 1
                count["Bytes"][1] += info.st_size
            except OSError as problem:
                count["Files"][4] += 1
                err(f"ERROR {problem.errno} Copying File {paths.to_windows(path)}\n{why(problem)}\n")
        if purge and os.path.isdir(goal_folder):
            for extra in sorted(set(os.listdir(goal_folder)) - set(files) - set(os.listdir(top)), key=str.lower):
                path = os.path.join(goal_folder, extra)
                kind = "Dirs" if os.path.isdir(path) else "Files"
                count[kind][5] += 1
                out(f"\t{'*EXTRA Dir' if kind == 'Dirs' else '  *EXTRA File'}\t\t{os.path.getsize(path):8}\t{extra}\n")
                if not only_list:
                    shutil.rmtree(path) if kind == "Dirs" else os.unlink(path)
    if "MOVE" in options and not only_list:
        for top, _, _ in os.walk(source, topdown=False):
            if not os.listdir(top):
                os.rmdir(top)
    if "NJS" not in options:
        out(f"\n{line}\n\n               Total    Copied   Skipped  Mismatch    FAILED    Extras\n")
        for name, row in count.items():
            out(f"{name:>8} :" + "".join(f"{n:>10}" for n in row) + "\n")
        spent = time.strftime("%H:%M:%S", time.gmtime(time.time() - began)).lstrip("0")
        out(f"   Times :   {spent}\n   Ended : {time.strftime('%A, %B %d, %Y %I:%M:%S %p')}\n\n")
    return (1 if count["Files"][1] else 0) | (2 if count["Files"][5] or count["Dirs"][5] else 0) | (8 if count["Files"][4] else 0)


def tool_attrib(shell, text):
    words = [w for w, _ in split(text)]
    change = [w for w in words if re.fullmatch(r"[+-][RHSAIrhsai]", w)]
    options = {w[1:].upper() for w in words if re.fullmatch(r"/[SDLsdl]", w)}
    names = [w for w in words if w not in change and not re.fullmatch(r"/[SDLsdl]", w)] or ["*"]
    code = 0
    for name in names:
        some = matches(name, everything="D" in options or not any(s in name for s in "*?"), hidden=True)
        if "S" in options:
            folder, last = os.path.split(real(name))
            fits = wild(last or "*").match
            some = [os.path.join(top, f) for top, folders, files in os.walk(folder or ".") for f in sorted(files + (folders if "D" in options else []), key=str.lower) if fits(f)]
        if not some:
            code = 0
            out(f"File not found - {name}\n")
        for path in some:
            if not change:
                marks = attributes(path)
                out(f"{'A' if 'A' in marks else ' '}  {'S' if 'S' in marks else ' '}{'H' if 'H' in marks else ' '}{'R' if 'R' in marks else ' '}{'I' if 'I' in marks else ' '}{'':13}{paths.to_windows(path)}\n")
                continue
            for word in change:
                on, mark = word[0] == "+", word[1].upper()
                try:
                    if mark == "R":
                        mode = os.stat(path).st_mode
                        os.chmod(path, mode & ~0o222 if on else mode | 0o200)
                    else:
                        try:
                            marks = set(os.getxattr(path, "user.DOS.attributes").decode())
                        except OSError:
                            marks = set()
                        if mark == "A":
                            marks.discard("a") if on else marks.add("a")
                        else:
                            marks.add(mark) if on else marks.discard(mark)
                        os.setxattr(path, "user.DOS.attributes", "".join(sorted(marks)).encode())
                except OSError as problem:
                    code = fail(f"{why(problem)} - {paths.to_windows(path)}")
    return code


def tool_tree(shell, text):
    found, names = switches(text)
    top = real(names[0]) if names else "."
    if not os.path.isdir(top):
        return fail(f"Invalid path - {names[0].upper()}\nNo subfolders exist ")
    plain = "A" in found
    branch, last, pipe = ("+---", "\\---", "|   ") if plain else ("├───", "└───", "│   ")
    _, _, serial, _ = volume(top)
    out(f"Folder PATH listing\nVolume serial number is {serial}\n{paths.to_windows(top) if names else paths.to_windows(top)[:2] + '.'}\n")
    seen = 0

    def show(folder, lead):
        nonlocal seen
        try:
            entries = sorted((e for e in os.scandir(folder) if not e.name.startswith(".")), key=lambda e: e.name.lower())
        except OSError:
            return
        folders = [e for e in entries if e.is_dir(follow_symlinks=False)]
        files = [e for e in entries if not e.is_dir(follow_symlinks=False)]
        if "F" in found:
            for file in files:
                out(f"{lead}{pipe if folders else '    '}{file.name}\n")
            if files:
                out(f"{lead}{pipe.rstrip() if folders else ''}\n")
        for i, inner in enumerate(folders):
            seen += 1
            final = i == len(folders) - 1
            out(f"{lead}{last if final else branch}{inner.name}\n")
            show(inner.path, lead + ("    " if final else pipe))
    show(top, "")
    if not seen:
        out("No subfolders exist \n\n")
    return 0


# ---------------------------------------------------------------- text

def input_lines(names, text_of=None):
    """(name, lines) of files, or of what comes in."""
    if not names:
        data = sys.stdin.buffer.read()
        yield None, decode(data).split("\n")
        return
    for name in names:
        some = matches(name, hidden=True)
        if not some:
            yield name, None
        for path in some:
            try:
                with open(path, "rb") as f:
                    yield as_shown(path, name), decode(f.read()).split("\n")
            except OSError:
                yield name, None


def decode(data):
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = data.decode("utf-16", "replace")
    else:
        text = data.decode("utf-8", "surrogateescape")
    text = text.replace("\r\n", "\n")
    return text[:-1] if text.endswith("\n") else text


def tool_find(shell, text):
    # The text to look for is in quotes and can hold anything
    text = text.strip()
    quoted = re.search(r'"((?:[^"]|"")*)"', text)
    if not quoted:
        words = [w for w in text.split() if not w.startswith("/")]
        if not words:
            return fail("FIND: Parameter format not correct", 2)
        what, rest = words[0], text.replace(words[0], "", 1)
    else:
        what, rest = quoted[1].replace('""', '"'), text[:quoted.start()] + " " + text[quoted.end():]
    found, names = switches(rest)
    small = "I" in found
    needle = what.lower() if small else what
    code = 1
    for name, lines in input_lines(names):
        if lines is None:
            err(f"File not found - {name.upper()}\n")
            continue
        hits = [(n, line) for n, line in enumerate(lines, 1) if (needle != "" and needle in (line.lower() if small else line)) != ("V" in found)]
        if lines == [""]:
            hits = []
        if hits:
            code = 0
        if "C" in found:
            out(f"\n---------- {name.upper()}: {len(hits)}\n" if name else f"{len(hits)}\n")
            continue
        if name:
            out(f"\n---------- {name.upper()}\n")
        out("".join((f"[{n}]" if "N" in found else "") + line + "\n" for n, line in hits))
    return code


def findstr_pattern(text, regex, small, whole):
    if not regex:
        pattern = re.escape(text)
    else:
        parts, at = [], 0
        while at < len(text):
            sign = text[at]
            two = text[at:at + 2]
            if sign == "\\" and two == "\\<":
                parts.append(r"\b(?=\w)")
                at += 2
            elif two == "\\>":
                parts.append(r"\b(?<=\w)")
                at += 2
            elif sign == "\\" and at + 1 < len(text):
                parts.append(re.escape(text[at + 1]))
                at += 2
            elif sign == "[":
                end = text.find("]", at + 2)
                if end < 0:
                    parts.append(r"\[")
                    at += 1
                else:
                    parts.append("[" + text[at + 1:end].replace("\\", "\\\\").replace("[", "\\[") + "]")
                    at = end + 1
            elif sign in ".*^$":
                parts.append(sign if sign != "*" or parts else re.escape(sign))
                at += 1
            else:
                parts.append(re.escape(sign))
                at += 1
        pattern = "".join(parts)
    if whole:
        pattern = f"(?:{pattern})\\Z"
    return re.compile(pattern, re.I if small else 0)


def tool_findstr(shell, text):
    text = text.replace('\\"', "\x00")
    words, options, names, wanted, literal = split(text), set(), [], [], None
    at = 0
    while at < len(words):
        word = words[at][0].replace("\x00", '"')
        at += 1
        if word.startswith("/") and len(word) > 1 and not (wanted and os.path.exists(word)):
            low = word[1:].lower()
            if low[:2] in ("c:", "g:", "f:", "d:", "a:") or low[:1] == "c" and len(low) > 1 and low[1] == ":":
                value = word[3:]
                if low[0] == "c":
                    wanted.append((value, True))
                elif low[0] == "g":
                    try:
                        wanted += [(line, None) for line in lines_of(real(value)) if line]
                    except OSError:
                        return fail(f"FINDSTR: Cannot open {value}", 2)
                elif low[0] == "f":
                    names += [line for line in lines_of(real(value)) if line]
            elif low == "offline":
                pass
            else:
                options.update(low.upper())
        elif not wanted:
            wanted += [(w, None) for w in word.split(" ") if w]
        else:
            names.append(word)
    if not wanted:
        return fail("FINDSTR: Bad command line", 2)
    if "L" in options:
        literal = True
    elif "R" in options:
        literal = False
    patterns = []
    for what, whole_text in wanted:
        plain = literal if literal is not None else True if whole_text else not re.search(r"[.*\[\]^$\\]", what)
        try:
            patterns.append((findstr_pattern(what, not plain, "I" in options, "X" in options), "B" in options or "X" in options, "E" in options))
        except re.error:
            return fail(f"FINDSTR: Bad pattern {what}", 2)

    def hit(line):
        for pattern, begin, end in patterns:
            if end:
                if any(m.end() == len(line) and (not begin or m.start() == 0) for m in pattern.finditer(line)):
                    return True
            elif pattern.match(line) if begin else pattern.search(line):
                return True
        return False
    if "S" in options:
        listing = []
        for name in names or ["*"]:
            folder, last = os.path.split(real(name))
            fits = wild(last).match
            for top, folders, files in os.walk(folder or "."):
                folders.sort(key=str.lower)
                for file in sorted(files, key=str.lower):
                    if fits(file):
                        inner = os.path.relpath(os.path.join(top, file), folder or ".").replace("/", "\\")
                        listing.append((as_shown("x", name)[:-1] + inner, os.path.join(top, file)))
        sources = [(shown, path) for shown, path in listing]
    else:
        sources = []
        for name in names:
            some = matches(name)
            if not some:
                err(f"FINDSTR: Cannot open {name}\n")
            sources += [(as_shown(p, name), p) for p in some]
    code, many = 1, len(sources) > 1 or "S" in options or any(s in n for n in names for s in "*?")
    if not names and "S" not in options:
        sources = [(None, None)]
    for shown, path in sources:
        try:
            if path:
                with open(path, "rb") as f:
                    data = f.read()
            else:
                data = sys.stdin.buffer.read()
        except OSError:
            err(f"FINDSTR: Cannot open {shown}\n")
            continue
        if "P" in options and b"\0" in data[:4096]:
            continue
        lines = decode(data).split("\n") if data else []
        offset, result = 0, []
        for n, line in enumerate(lines, 1):
            if hit(line) != ("V" in options):
                code = 0
                if "M" in options:
                    result = [f"{shown}\n"]
                    break
                result.append((f"{shown}:" if many and shown else "") + (f"{n}:" if "N" in options else "") + (f"{offset}:" if "O" in options else "") + line + "\n")
            offset += len(line.encode("utf-8", "surrogateescape")) + 1
        out("".join(result))
    return code


def tool_sort(shell, text):
    text = text.strip()
    target = re.search(r'/o(?:utput)?\s+("[^"]*"|\S+)', text, re.I)
    if target:
        text = text.replace(target[0], " ")
    found, names = switches(text)
    lines = []
    for name, some in input_lines(names):
        if some is None:
            return fail(f"{name}{NOT_FOUND}")
        lines += some
    column = next((int(o[1:]) for o in found.get("all", []) if re.fullmatch(r"\+\d+", o)), 1) - 1
    unique = any(o.lower().startswith("uni") for o in found.get("all", []))
    lines.sort(key=lambda line: line[column:].lower(), reverse="R" in found)
    if unique:
        seen, kept = set(), []
        for line in lines:
            if line.lower() not in seen:
                kept.append(line)
                seen.add(line.lower())
        lines = kept
    result = "".join(line + "\n" for line in lines) if lines != [""] else ""
    if target:
        with open(real(target[1].strip('"')), "w", encoding="utf-8", errors="surrogateescape") as f:
            f.write(result)
    else:
        out(result)
    return 0


def tool_more(shell, text):
    found, names = switches(text)
    names = [n for n in names if not re.fullmatch(r"\+\d+", n)]
    lines = []
    for name, some in input_lines(names):
        if some is None:
            return fail(f"Cannot access file {paths.to_windows(real(name))}")
        lines += some
    if "S" in found:
        lines = [line for i, line in enumerate(lines) if line or not i or lines[i - 1]]
    if not os.isatty(1):
        out("\n".join(lines) + "\n")
        return 0
    room = shutil.get_terminal_size((80, 25)).lines - 1
    at = 0
    while at < len(lines):
        out("\n".join(lines[at:at + room]) + "\n")
        at += room
        if at < len(lines):
            pressed = key(f"-- More ({at * 100 // len(lines)}%) -- ")
            out("\r\x1b[K")
            if pressed in "qQ\x03":
                break
            room = 1 if pressed in "\r\n" else shutil.get_terminal_size((80, 25)).lines - 1
    return 0


def tool_fc(shell, text):
    found, names = switches(text)
    if len(names) != 2:
        return fail("FC: Insufficient number of file specifications", 2)
    a, b = (matches(n) for n in names)
    for some, name in ((a, names[0]), (b, names[1])):
        if not some:
            return fail(f"FC: cannot open {name.upper()} - No such file or folder", 2)
    shown = [n.upper() if i else n for i, n in enumerate(names)]
    out(f"Comparing files {shown[0]} and {shown[1]}\n")
    with open(a[0], "rb") as f, open(b[0], "rb") as g:
        x, y = f.read(), g.read()
    if "B" in found:
        if x == y:
            out("FC: no differences encountered\n\n\n")
            return 0
        for i, (m, n) in enumerate(zip(x, y)):
            if m != n:
                out(f"{i:08X}: {m:02X} {n:02X}\n")
        if len(x) != len(y):
            out(f"FC: {shown[0 if len(x) > len(y) else 1].upper()} longer than {shown[1 if len(x) > len(y) else 0].upper()}\n\n")
        return 1
    one, two = decode(x).split("\n"), decode(y).split("\n")
    small = "C" in found
    left, right = ([line.lower() for line in s] if small else s for s in (one, two))
    if left == right:
        out("FC: no differences encountered\n\n\n")
        return 0
    import difflib
    for kind, i, j, k, m in difflib.SequenceMatcher(None, left, right, autojunk=False).get_opcodes():
        if kind == "equal":
            continue
        for title, lines, start, end in ((shown[0], one, i, j), (shown[1].upper(), two, k, m)):
            out(f"***** {title}\n")
            out("".join((f"{n + 1:5}:  " if "N" in found else "") + lines[n] + "\n" for n in range(max(0, start - 1), min(len(lines), end + 1))))
        out("*****\n\n")
    out("\n")
    return 1


def tool_comp(shell, text):
    found, names = switches(text)
    if len(names) < 2:
        return fail("Can't find/open file: ", 2)
    one, two = real(names[0]), real(names[1])
    if os.path.isdir(two):
        two = os.path.join(two, os.path.basename(one))
    try:
        with open(one, "rb") as f, open(two, "rb") as g:
            x, y = f.read(), g.read()
    except OSError:
        return fail(f"Can't find/open file: {names[0] if not os.path.exists(one) else names[1]}", 2)
    out(f"Comparing {names[0]} and {names[1]}...\n")
    if len(x) != len(y):
        out("Files are different sizes.\n\n")
        return 1
    wrong = [i for i in range(len(x)) if x[i] != y[i]]
    for i in wrong[:10]:
        out(f"Compare error at OFFSET {i:X}\nfile1 = {x[i]:X}\nfile2 = {y[i]:X}\n")
    out("10 mismatches - ending compare\n\n" if len(wrong) > 10 else "Files compare OK\n\n" if not wrong else "\n")
    return 1 if wrong else 0


def tool_where(shell, text):
    words = [w for w, _ in split(text)]
    top, quiet, names = None, False, []
    while words:
        word = words.pop(0)
        if word.lower() == "/r" and words:
            top = real(words.pop(0))
        elif word.lower() == "/q":
            quiet = True
        elif not word.startswith("/"):
            names.append(word)
    code = 0
    for name in names:
        hits = []
        if top:
            fits = wild(name).match
            hits = [os.path.join(t, f) for t, _, files in os.walk(top) for f in files if fits(f)]
        else:
            from maxcmd.system import program_place
            for folder in [os.getcwd(), *(shell.names.get("PATH") or "").split(":")]:
                for ending in ("", ".exe", ".bat", ".cmd", ".com"):
                    pattern = wild(name + ending).match
                    if not any(s in name for s in "*?"):
                        path = os.path.join(folder, name + ending)
                        hits += [path] if os.path.isfile(path) and (ending or os.access(path, os.X_OK) or folder == os.getcwd()) else []
                    elif os.path.isdir(folder):
                        hits += [os.path.join(folder, f) for f in sorted(os.listdir(folder)) if pattern(f)]
            hits = list(dict.fromkeys(hits)) or program_place(name)
        if not hits:
            code = 1
            if not quiet:
                err("INFO: Could not find files for the given pattern(s).\n")
        elif not quiet:
            out("".join(h + "\n" for h in hits))
    return code


def tool_clip(shell, text):
    import subprocess
    data = sys.stdin.buffer.read()
    try:
        subprocess.run(["wl-copy"], input=data, check=False, stderr=subprocess.DEVNULL)
    except FileNotFoundError:
        return fail("The clipboard needs the MaxOS desktop.")
    return 0


def tool_forfiles(shell, text):
    words = [w for w, _ in split(text)]
    top, mask, deep, command, age = ".", "*", False, 'cmd /c echo @file', None
    while words:
        word = words.pop(0).lower()
        if word == "/s":
            deep = True
        elif words and word in ("/p", "/m", "/c", "/d"):
            value = words.pop(0)
            if word == "/p":
                top = real(value)
            elif word == "/m":
                mask = value
            elif word == "/c":
                command = value
            else:
                age = value
    fits, found = wild(mask).match, False
    for folder, folders, files in os.walk(top):
        folders.sort(key=str.lower)
        for name in sorted(files + folders, key=str.lower):
            path = os.path.join(folder, name)
            if not fits(name):
                continue
            days = (time.time() - os.lstat(path).st_mtime) / 86400
            if age and re.fullmatch(r"[+-]?\d+", age) and not (days >= -int(age) if age.startswith("-") else days <= 0):
                continue
            found = True
            stem, _, ending = name.rpartition(".")
            values = {"@FILE": f'"{name}"', "@FNAME": f'"{stem or name}"', "@EXT": f'"{ending if stem else ""}"', "@PATH": f'"{paths.to_windows(path)}"', "@RELPATH": '".\\' + os.path.relpath(path, top).replace("/", "\\") + '"',
                      "@ISDIR": str(os.path.isdir(path)).upper(), "@FSIZE": str(os.path.getsize(path)), "@FDATE": time.strftime("%m/%d/%Y", time.localtime(os.path.getmtime(path))), "@FTIME": time.strftime("%I:%M:%S %p", time.localtime(os.path.getmtime(path)))}
            line = re.sub("|".join(sorted(values, key=len, reverse=True)), lambda m: values[m[0].upper()], command, flags=re.I)
            line = re.sub(r"0x([0-9a-f]{2})", lambda m: chr(int(m[1], 16)), line, flags=re.I)
            shell.execute(re.sub(r"^cmd(\.exe)?\s+/c\s+", "", line, flags=re.I))
        if not deep:
            break
    return 0 if found else fail("ERROR: Files of type \"%s\" not found." % mask)


def tool_expand(shell, text):
    names = [w for w, _ in split(text) if not w.startswith("-")]
    if len(names) < 1:
        return fail("No source file is given.")
    target = real(names[-1]) if len(names) > 1 else "."
    return shell.spawn(["7z", "x", "-y", "-bso0", f"-o{target}", real(names[0])])


def tool_replace(shell, text):
    found, names = switches(text)
    if not names:
        return fail("Source path required", 11)
    to, done = real(names[1]) if len(names) > 1 else ".", 0
    for path in matches(names[0]):
        goal = os.path.join(to, os.path.basename(path))
        if os.path.exists(goal) != ("A" in found):
            out(f"{'Adding' if 'A' in found else 'Replacing'} {paths.to_windows(goal)}\n")
            shutil.copy2(path, goal)
            done += 1
    out(f"\n{done} file(s) {'added' if 'A' in found else 'replaced'}\n" if done else "No files replaced\n")
    return 0


# ---------------------------------------------------------------- the language itself

def cmd_echo(shell, text):
    if text[:1] in (".", ":", ",", ";", "(", "+", "/", "\\", "[", "]", "="):
        out(text[1:] + "\n")
        return None
    word = text.strip().lower()
    if not word:
        out(f"ECHO is {'on' if shell.echo else 'off'}.\n")
    elif word in ("on", "off"):
        shell.echo = word == "on"
    else:
        out(text[1:] + "\n")
    return None


def cmd_set(shell, text):
    text = text.lstrip()
    if re.match(r"/a\b", text, re.I):
        return calculate(shell, text[2:].strip())
    ask_for = re.match(r"/p\b\s*", text, re.I)
    if ask_for:
        text = text[ask_for.end():]
    if text.startswith('"'):
        end = text.rfind('"')
        text = text[1:end] if end > 0 else text[1:]
    name, sign, value = text.partition("=")
    if not sign:
        shown = shell.everything()
        name = name.strip().lower()
        some = [f"{k}={shown[k]}\n" for k in sorted(shown, key=str.lower) if k.lower().startswith(name)]
        if not some:
            return fail(f"Environment variable {text.strip()} not defined")
        out("".join(some))
        return 0
    if ask_for:
        out(value.strip('"') if value.startswith('"') else value)
        line = b""
        while not line.endswith(b"\n"):
            got = os.read(0, 1)
            if not got:
                break
            line += got
        value = line.decode("utf-8", "surrogateescape").rstrip("\r\n")
        if not value:
            return 1
    if not name:
        return fail(SYNTAX)
    set_name(shell, name, value)
    return 0 if ask_for else None


def set_name(shell, name, value):
    if not value:
        if name in shell.names:
            del shell.names[name]
        return
    if name.upper() == "PATH" and (";" in value or "\\" in value):
        parts = []
        for part in value.split(";"):
            parts += [paths.to_unix(part)] if paths.is_windows(part) else part.split(":")
        value = ":".join(p for p in parts if p)
    shell.names[name] = value


def calculate(shell, text):
    """SET /A: whole numbers of 32 bits, with the operators of C."""
    text = text.replace('"', "")
    tokens = re.findall(r"0x[0-9a-fA-F]+|\d+|<<=|>>=|<<|>>|[-+*/%&^|]=|[-+*/%&^|~!()=,]|[A-Za-z_@#$][\w@#$.]*|\S", text)
    at = 0

    def wrap(n):
        return (int(n) + 2**31) % 2**32 - 2**31

    def peek():
        return tokens[at] if at < len(tokens) else ""

    def take():
        nonlocal at
        at += 1
        return tokens[at - 1]

    def value_of(name):
        value = shell.value(name)
        try:
            return number(value) if value else 0
        except Bad:
            return 0

    def series():
        result = assign()
        while peek() == ",":
            take()
            result = assign()
        return result

    def assign():
        if re.match(r"[A-Za-z_@#$]", peek()) and at + 1 < len(tokens) and re.fullmatch(r"(<<|>>|[-+*/%&^|])?=", tokens[at + 1]):
            name, sign = take(), take()
            right = assign()
            if sign != "=":
                right = operate(sign[:-1], value_of(name), right)
            shell.names[name] = str(right)
            return right
        return binary(0)
    levels = [["|"], ["^"], ["&"], ["<<", ">>"], ["+", "-"], ["*", "/", "%"]]

    def operate(sign, a, b):
        if sign in "/%" and b == 0:
            raise ZeroDivisionError
        if sign == "/":
            return wrap(abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1))
        if sign == "%":
            return wrap(abs(a) % abs(b) * (-1 if a < 0 else 1))
        return wrap({"+": a + b, "-": a - b, "*": a * b, "&": a & b, "|": a | b, "^": a ^ b, "<<": a << min(b, 64) if b >= 0 else 0, ">>": a >> b if b >= 0 else 0}[sign])

    def binary(level):
        if level == len(levels):
            return unary()
        left = binary(level + 1)
        while peek() in levels[level]:
            sign = take()
            left = operate(sign, left, binary(level + 1))
        return left

    def unary():
        sign = take() if at < len(tokens) else ""
        if sign == "-":
            return wrap(-unary())
        if sign == "+":
            return unary()
        if sign == "~":
            return ~unary()
        if sign == "!":
            return int(not unary())
        if sign == "(":
            inner = series()
            if peek() != ")":
                raise Bad("(")
            take()
            return inner
        if re.match(r"\d", sign):
            return wrap(number(sign))
        if re.match(r"[A-Za-z_@#$]", sign):
            return value_of(sign)
        raise Bad(sign)
    try:
        result = series()
        if at < len(tokens):
            raise Bad(peek())
    except ZeroDivisionError:
        return fail("Divide by zero error.", 1073750993 & 255 or 1)
    except (Bad, KeyError, ValueError):
        return fail("Missing operand." if at >= len(tokens) else "Missing operator.", 1)
    if not shell.batch:
        out(str(result) + ("\n" if shell.interactive else ""))
    return None


def cmd_if(shell, text):
    raise Bad("if")


def cmd_goto(shell, text):
    label = text.strip()
    if not shell.batch:
        return None
    if label.lower() == ":eof":
        raise Goto("eof")
    raise Goto(re.split(r"[\s:+,;=]", label.lstrip(": "))[0].lower())


def cmd_call(shell, text):
    text = text.strip()
    if not text:
        return 0
    text = shell.percent(text)
    if text.startswith(":") and shell.batch:
        label, _, rest = text.partition(" ")
        batch = shell.batch
        if label.lower() == ":eof":
            return None
        at = shell.find_label(batch, label[1:].lower())
        here = batch.at
        shell.run_batch(batch.path, rest, at, batch.lines)
        batch.at = here
        return None
    if re.match(r"(if|for)\b", text, re.I):
        shell.parse_and_run(Parser(text))
        return None
    name, rest = shell.first_word(text)
    shell.dispatch(name, rest, text, called=True)
    return None


def cmd_exit(shell, text):
    found = re.match(r"\s*(/b)?\s*(-?\d+)?", text, re.I)
    if found[2]:
        shell.errorlevel = int(found[2])
    if found[1] and shell.batch:
        raise Leave()
    raise Exit(shell.errorlevel)


def cmd_shift(shell, text):
    start = re.search(r"/(\d)", text)
    at = int(start[1]) if start else 0
    if shell.batch and len(shell.batch.words) > at:
        del shell.batch.words[at]
    return None


def cmd_setlocal(shell, text):
    if not shell.batch:
        return None
    shell.saved.append((shell.names.copy(), shell.delayed, os.getcwd()))
    if "enabledelayedexpansion" in text.lower():
        shell.delayed = True
    elif "disabledelayedexpansion" in text.lower():
        shell.delayed = False
    return None


def cmd_endlocal(shell, text):
    if shell.saved and shell.batch:
        shell.names, shell.delayed, here = shell.saved.pop()
        move_to(here)
    return None


def cmd_pause(shell, text):
    pressed = key("Press any key to continue . . . ")
    out("\n")
    if pressed == "\x03":
        raise KeyboardInterrupt
    return 0


def cmd_title(shell, text):
    if os.isatty(1):
        out(f"\x1b]0;{text.strip()}\x07")
    return 0


def cmd_cls(shell, text):
    out("\x1b[H\x1b[2J\x1b[3J")
    return 0


COLORS = [0, 4, 2, 6, 1, 5, 3, 7]


def cmd_color(shell, text):
    code = text.strip().lower()
    if not code:
        out("\x1b[0m")
        return 0
    if not re.fullmatch(r"[0-9a-f]{1,2}", code) or (len(code) == 2 and code[0] == code[1]):
        return 1
    back, front = (int(code[0], 16), int(code[1], 16)) if len(code) == 2 else (None, int(code, 16))
    signs_ = [str((90 if front > 7 else 30) + COLORS[front & 7])]
    if back is not None:
        signs_.append(str((100 if back > 7 else 40) + COLORS[back & 7]))
    out(f"\x1b[{';'.join(signs_)}m")
    return 0


def cmd_date(shell, text):
    if "/t" in text.lower():
        out(time.strftime("%a %m/%d/%Y \n"))
        return 0
    if not text.strip():
        out(f"The current date is: {shell.value('DATE')} \n")
        return 0
    return shell.tools["explain"](shell, " date")


def cmd_time(shell, text):
    if "/t" in text.lower():
        out(time.strftime("%I:%M %p\n"))
        return 0
    if not text.strip():
        out(f"The current time is: {shell.value('TIME')}\n")
        return 0
    return shell.tools["explain"](shell, " time")


def cmd_ver(shell, text):
    version = ""
    try:
        with open("/etc/os-release", encoding="utf-8") as f:
            version = re.search(r'(?m)^VERSION_ID="?([\d.]+)', f.read())[1]
    except (OSError, TypeError):
        pass
    out(f"\nMaxOS [Version {version or '1.0'}, Linux {os.uname().release}]\n")
    return 0


def cmd_vol(shell, text):
    letter, label, serial, _ = volume(real(text.strip()) if text.strip() else ".")
    out(f" Volume in drive {letter} is {label}\n Volume Serial Number is {serial}\n")
    return 0


def cmd_path(shell, text):
    text = text.strip().lstrip("=").strip()
    if not text:
        out(f"PATH={shell.names.get('PATH') or ''}\n")
        return 0
    set_name(shell, "PATH", "" if text == ";" else text)
    return 0


def cmd_prompt(shell, text):
    if text.strip():
        shell.names["PROMPT"] = text.strip()
    elif "PROMPT" in shell.names:
        del shell.names["PROMPT"]
    return 0


def cmd_nothing(shell, text):
    return None


def cmd_verify(shell, text):
    if not text.strip():
        out("VERIFY is on.\n")
    return 0


def cmd_start(shell, text):
    text = text.strip()
    title = re.match(r'"[^"]*"\s*', text)
    if title:
        text = text[title.end():]
    wait_for_it, folder = False, None
    while found := re.match(r"/(d|affinity|node)\s*(\"[^\"]*\"|\S+)\s*|/(\w+)\s*", text, re.I):
        if found[1] and found[1].lower() == "d":
            folder = real(found[2].strip('"'))
        elif found[3]:
            wait_for_it |= found[3].lower() in ("wait", "b") and found[3].lower() == "wait"
        text = text[found.end():]
    here = os.getcwd()
    if folder:
        move_to(folder)
    try:
        if not text:
            shell.spawn(["maxos-terminal"], wait_for_it=False)
            return 0
        name, rest = shell.first_word(text)
        path = shell.find_program(name)
        if path and not path.lower().endswith((".bat", ".cmd", ".ps1", ".msi", ".lnk")) and os.access(path, os.X_OK) and not path.lower().endswith(".exe"):
            graphical = shell.spawn(["maxos-open", "--run", text], wait_for_it=False)
            return graphical
        target = path or paths.to_unix(name) if path or os.path.exists(paths.to_unix(name)) else None
        if target and not rest.strip():
            return shell.spawn(["maxos-open", target], wait_for_it=wait_for_it)
        if path and path.lower().endswith((".exe", ".com")):
            return shell.spawn(["maxos-wine", "run", path, *[w for w, _ in split(rest)]], wait_for_it=wait_for_it)
        return shell.spawn(["maxos-open", "--run", text], wait_for_it=wait_for_it)
    finally:
        move_to(here)


def cmd_assoc(shell, text):
    """What kind of file an ending stands for, and which app opens it."""
    import subprocess
    ending = text.strip().partition("=")[0]
    if "=" in text:
        return fail("Choose apps for files in Settings, Default apps.  (settings defaults)")
    if not ending:
        ending = ""
        some = [".txt", ".pdf", ".jpg", ".png", ".mp3", ".mp4", ".zip", ".html", ".docx", ".exe", ".bat", ".ps1", ".sh"]
    else:
        some = [ending]
    code = 0
    for one in some:
        import mimetypes
        kind = mimetypes.guess_type("x" + one)[0]
        if not kind:
            kind = subprocess.run(["xdg-mime", "query", "filetype", "x" + one], capture_output=True, text=True, check=False).stdout.strip()
        if not kind:
            code = fail(f"File association not found for extension {one}")
        else:
            out(f"{one}={kind}\n")
    return code


def cmd_ftype(shell, text):
    import subprocess
    kind = text.strip()
    if not kind:
        return fail("Type a kind of file, such as  ftype application/pdf")
    app = subprocess.run(["xdg-mime", "query", "default", kind], capture_output=True, text=True, check=False).stdout.strip()
    if not app:
        return fail(f"File type '{kind}' not found or no open command associated with it.", 2)
    out(f"{kind}={app.removesuffix('.desktop')}\n")
    return 0


def help_text(name):
    from maxcmd.system import tool_help
    return tool_help(None, " " + name)


COMMANDS = {
    "assoc": cmd_assoc, "break": cmd_nothing, "call": cmd_call, "cd": cmd_cd, "chdir": cmd_cd, "cls": cmd_cls, "color": cmd_color, "copy": cmd_copy, "date": cmd_date, "del": cmd_del,
    "dir": cmd_dir, "echo": cmd_echo, "endlocal": cmd_endlocal, "erase": cmd_del, "exit": cmd_exit, "ftype": cmd_ftype, "goto": cmd_goto, "md": cmd_md, "mkdir": cmd_md, "mklink": cmd_mklink,
    "move": cmd_move, "path": cmd_path, "pause": cmd_pause, "popd": cmd_popd, "prompt": cmd_prompt, "pushd": cmd_pushd, "rd": cmd_rd, "rmdir": cmd_rd, "rem": cmd_nothing, "ren": cmd_ren,
    "rename": cmd_ren, "set": cmd_set, "setlocal": cmd_setlocal, "shift": cmd_shift, "start": cmd_start, "time": cmd_time, "title": cmd_title, "type": cmd_type, "ver": cmd_ver, "verify": cmd_verify, "vol": cmd_vol,
}
TOOLS = {
    "attrib": tool_attrib, "clip": tool_clip, "comp": tool_comp, "expand": tool_expand, "fc": tool_fc, "find": tool_find, "findstr": tool_findstr, "forfiles": tool_forfiles, "more": tool_more,
    "replace": tool_replace, "robocopy": tool_robocopy, "sort": tool_sort, "tree": tool_tree, "where": tool_where, "xcopy": tool_xcopy,
}
