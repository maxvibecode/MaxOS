# SPDX-License-Identifier: GPL-3.0-or-later
"""The Command Prompt language: runs single lines and batch files on MaxOS.

The order of steps is the one of Windows: percent signs are filled in while a line is
read, then it is taken apart at & | < > ( ), FOR variables and !NAME! are filled in just
before a command runs. Commands work on the real files of MaxOS; paths are shown the
Windows way.
"""
import os
import re
import signal
import sys
import time

import maxos_paths as paths

SPECIAL = "&|<>()"
BLANK = " \t,;=\v\f\xa0"


class Exit(Exception):
    """Leaves the interpreter."""


class Leave(Exception):
    """Leaves one batch file or subroutine."""


class Goto(Exception):
    pass


class Bad(Exception):
    """A line that makes no sense."""


def out(text, to=1):
    data = text.encode("utf-8", "surrogateescape")
    while data:
        try:
            data = data[os.write(to, data):]
        except BrokenPipeError:
            os._exit(1)


def err(text):
    out(text, 2)


def lines_of(path):
    with open(path, "rb") as f:
        data = f.read()
    for code in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(code).replace("\r\n", "\n").replace("\r", "\n").split("\n")
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1").split("\n")


class Names(dict):
    """Variables. Windows does not tell PATH and Path apart."""

    def __init__(self, items=()):
        super().__init__()
        self.keys_as_written = {}
        for key, value in dict(items).items():
            self[key] = value

    def __setitem__(self, key, value):
        self.keys_as_written.setdefault(key.upper(), key)
        super().__setitem__(key.upper(), value)

    def __getitem__(self, key):
        return super().__getitem__(key.upper())

    def __delitem__(self, key):
        self.keys_as_written.pop(key.upper(), None)
        super().__delitem__(key.upper())

    def __contains__(self, key):
        return super().__contains__(key.upper())

    def get(self, key, otherwise=None):
        return super().get(key.upper(), otherwise)

    def copy(self):
        other = Names()
        dict.update(other, self)
        other.keys_as_written = dict(self.keys_as_written)
        return other

    def written(self):
        return {self.keys_as_written[k]: v for k, v in self.items()}


# ---------------------------------------------------------------- the parts of a line

class Command:
    def __init__(self, text, quiet=False):
        self.text, self.quiet, self.redirects = text, quiet, []


class Block:
    def __init__(self, items):
        self.items, self.redirects, self.quiet = items, [], False


class Two:
    """Two commands with & && || or | between them."""

    def __init__(self, how, first, second):
        self.how, self.first, self.second, self.redirects = how, first, second, []


class If:
    def __init__(self, small, negate, test, then, otherwise):
        self.small, self.negate, self.test, self.then, self.otherwise, self.redirects = small, negate, test, then, otherwise, []


class For:
    def __init__(self, kind, option, name, items, body):
        self.kind, self.option, self.name, self.items, self.body, self.redirects = kind, option, name, items, body, []


class Parser:
    """Takes one line apart, and asks for more lines while a bracket is open."""

    def __init__(self, text, more=None):
        self.text, self.at, self.more = text, 0, more

    def line(self):
        node = self.sequence(0)
        self.blanks()
        if self.at < len(self.text) and self.text[self.at] == ")":  # a stray bracket ends the line
            self.at = len(self.text)
        return node

    def look(self, n=1):
        return self.text[self.at:self.at + n]

    def fetch(self):
        """Adds the next line of the file. False at its end."""
        new = self.more() if self.more else None
        if new is None:
            return False
        self.text += "\n" + new
        return True

    def blanks(self, extra=""):
        while self.at < len(self.text) and self.text[self.at] in BLANK + extra:
            self.at += 1

    def sequence(self, depth):
        items = []
        while True:
            self.blanks("\n" if depth else "")
            if self.at >= len(self.text):
                if depth and self.fetch():
                    continue
                if depth:
                    raise Bad("")
                break
            if self.look() == ")" and depth:
                break
            if self.look() == "\n":
                break
            if self.look() == ":" and depth:  # a label or remark inside a block
                end = self.text.find("\n", self.at)
                self.at = len(self.text) if end < 0 else end
                continue
            node = self.either(depth)
            if node is not None:
                items.append(node)
            self.blanks()
            if self.look() == "&" and self.look(2) != "&&":
                self.at += 1
                continue
            if self.look() == "\n" and depth:
                continue
            if self.at >= len(self.text) and depth:
                continue
            break
        if not items:
            return None
        node = items[0]
        for following in items[1:]:
            node = Two("&", node, following)
        return node

    def either(self, depth):
        node = self.both(depth)
        while self.blanks() or self.look(2) == "||":
            self.at += 2
            node = Two("||", node, self.after("||", self.both, depth))
        return node

    def both(self, depth):
        node = self.pipe(depth)
        while self.blanks() or self.look(2) == "&&":
            self.at += 2
            node = Two("&&", node, self.after("&&", self.pipe, depth))
        return node

    def pipe(self, depth):
        node = self.command(depth)
        while self.blanks() or (self.look() == "|" and self.look(2) != "||"):
            self.at += 1
            node = Two("|", node, self.after("|", self.command, depth))
        return node

    def after(self, sign, part, depth):
        self.blanks()
        if depth and self.look() in ("", "\n"):
            self.blanks("\n")
            while self.at >= len(self.text) and self.fetch():
                self.blanks("\n")
        node = part(depth)
        if node is None:
            raise Bad(sign)
        return node

    def command(self, depth):
        quiet, redirects = False, []
        while True:
            self.blanks()
            if self.look() == "@":
                quiet = True
                self.at += 1
                continue
            if not self.redirect(redirects, depth):
                break
        if self.look() in ("&", "|"):
            raise Bad(self.look())
        if self.look() == "(":
            self.at += 1
            inner = self.sequence(depth + 1)
            self.blanks("\n")
            while self.at >= len(self.text) and self.fetch():
                self.blanks("\n")
            if self.look() != ")":
                raise Bad(self.look() or ")")
            self.at += 1
            node = Block([inner] if inner else [])
            while self.blanks() or self.redirect(redirects, depth):
                pass
            node.redirects, node.quiet = redirects, quiet
            return node
        if self.at >= len(self.text) or self.look() in ("\n", ")"):
            return Command("", quiet) if quiet or redirects else None
        word = re.match(r"[A-Za-z]+", self.text[self.at:])
        name, following = (word[0].lower(), self.text[self.at + word.end():][:1]) if word else ("", "")
        if name == "rem" and following in ("", " ", "\t", "\n", ".", "/"):
            end = self.text.find("\n", self.at)
            self.at = len(self.text) if end < 0 else end
            return Command("rem", quiet)
        if name == "if" and following and (following in BLANK or following in "/\""):
            node = self.condition(depth)
        elif name == "for" and following and following in BLANK + "/":
            node = self.loop(depth)
        else:
            node = Command(self.rest(depth, redirects), quiet)
        node.redirects, node.quiet = redirects, quiet
        return node

    def caret(self):
        """^ takes the meaning from the next sign, and joins lines at their end."""
        self.at += 1
        if self.at >= len(self.text):
            if not self.fetch():
                return ""
        if self.look() == "\n":
            self.at += 1
            if self.at >= len(self.text):
                return ""
        sign = self.look()
        self.at += 1
        return sign

    def rest(self, depth, redirects):
        text, quoted = [], False
        while True:
            if self.at >= len(self.text):
                break
            sign = self.look()
            if sign == "\n":
                break
            if sign == '"':
                quoted = not quoted
            elif not quoted:
                if sign == "^":
                    text.append(self.caret())
                    continue
                if sign in "&|" or (sign == ")" and depth):
                    break
                if sign in "<>" or (sign.isdigit() and self.text[self.at + 1:self.at + 2] in ("<", ">") and (not text or text[-1] in BLANK + ")")):
                    self.redirect(redirects, depth)
                    continue
            text.append(sign)
            self.at += 1
        return "".join(text)

    def word(self, depth, stop=""):
        """The next word, with its quotes."""
        self.blanks()
        text, quoted = [], False
        while self.at < len(self.text):
            sign = self.look()
            if sign == "\n":
                break
            if sign == '"':
                quoted = not quoted
            elif not quoted:
                if sign == "^":
                    text.append(self.caret())
                    continue
                if sign in BLANK or sign in "&|<>" + stop or (sign == ")" and depth):
                    break
            text.append(sign)
            self.at += 1
        return "".join(text)

    def redirect(self, redirects, depth):
        found = re.match(r"([0-9]?)(>>|>|<)(&([0-9]))?", self.text[self.at:])
        if not found:
            return False
        self.at += found.end()
        number = int(found[1]) if found[1] else 0 if found[2] == "<" else 1
        if found[3]:
            redirects.append((number, "&", int(found[4])))
            return True
        target = self.word(depth)
        if not target:
            raise Bad(self.look())
        redirects.append((number, found[2], target))
        return True

    def condition(self, depth):
        self.at += 2
        small = negate = False
        while True:
            self.blanks()
            word = re.match(r"/i\b|not\b", self.text[self.at:], re.I)
            if not word:
                break
            small, negate = small or word[0].lower() == "/i", negate or word[0].lower() == "not"
            self.at += word.end()
        first = self.word(depth, "(")
        kind = first.lower()
        if kind in ("exist", "defined", "errorlevel", "cmdextversion"):
            test = (kind, self.word(depth, "("))
        else:
            self.at -= 0
            start = self.at
            while self.at < len(self.text) and self.text[self.at] in " \t":
                self.at += 1
            if self.look(2) == "==":
                self.at += 2
                test = ("==", first, self.word(depth))
            elif self.look() == "=":
                raise Bad("=")
            else:
                self.at = start
                sign = self.word(depth).lower()
                if sign not in ("equ", "neq", "lss", "leq", "gtr", "geq"):
                    raise Bad(sign or first)
                test = (sign, first, self.word(depth))
        then = self.body(depth)
        otherwise, before = None, self.at
        self.blanks()
        if re.match(r"else\b", self.text[self.at:], re.I) and isinstance(then, Block):
            self.at += 4
            otherwise = self.body(depth)
        else:
            self.at = before
        return If(small, negate, test, then, otherwise)

    def body(self, depth):
        """What IF and FOR do. A bracket can only start on the same line."""
        self.blanks()
        node = self.either_plain(depth)
        if node is None:
            raise Bad("")
        return node

    def either_plain(self, depth):
        # IF and FOR take everything up to the end of the line, "&" too
        node = self.either(depth)
        if isinstance(node, Block):
            return node
        while self.blanks() or (self.look() == "&" and self.look(2) != "&&"):
            self.at += 1
            following = self.either(depth)
            if following is None:
                break
            node = Two("&", node, following)
        return node

    def loop(self, depth):
        self.at += 3
        kind, option = "", ""
        self.blanks()
        found = re.match(r"/([dlrf])(?![a-z])", self.text[self.at:], re.I)
        if found:
            kind = found[1].lower()
            self.at += found.end()
            self.blanks()
            if kind in "rf" and self.look() != "%":
                option = self.word(depth)
                self.blanks()
        if self.look() != "%" or not self.text[self.at + 1:self.at + 2].strip():
            raise Bad(self.word(depth) or "for")
        name = self.text[self.at + 1]
        self.at += 2
        self.blanks()
        if not re.match(r"in\b", self.text[self.at:], re.I):
            raise Bad(self.word(depth))
        self.at += 2
        self.blanks()
        if self.look() != "(":
            raise Bad(self.word(depth))
        self.at += 1
        items, quoted = [], False
        while True:
            if self.at >= len(self.text) and not self.fetch():
                raise Bad(")")
            sign = self.look()
            if sign == '"':
                quoted = not quoted
            elif not quoted and sign == "^":
                items.append(self.caret())
                continue
            elif not quoted and sign == ")":
                break
            elif sign == "\n":
                sign, quoted = " ", False
            items.append(sign)
            self.at += 1
        self.at += 1
        self.blanks()
        if not re.match(r"do\b", self.text[self.at:], re.I):
            raise Bad(self.word(depth))
        self.at += 2
        return For(kind, option, name, "".join(items), self.body(depth))


# ---------------------------------------------------------------- words and switches

def split(text, delimiters=" \t"):
    """The words of a command: [(text without quotes, was quoted)]."""
    words, word, quoted, any_quote = [], [], False, False
    for sign in text:
        if sign == '"':
            quoted, any_quote = not quoted, True
        elif sign in delimiters and not quoted:
            if word or any_quote:
                words.append(("".join(word), any_quote))
            word, any_quote = [], False
        else:
            word.append(sign)
    if word or any_quote:
        words.append(("".join(word), any_quote))
    return words


def switches(text, delimiters=" \t,;="):
    """({"S": "", "A": "D"}, [names]) from "/s /a:d name", also when written together."""
    found, names = {}, []
    word, quoted, in_switch, any_quote = [], False, False, False

    def end():
        nonlocal word, any_quote, in_switch
        if in_switch:
            text = "".join(word)
            found[text[:1].upper()] = text[1:].lstrip(":")
            found.setdefault("all", []).append(text)
        elif word or any_quote:
            names.append("".join(word))
        word, any_quote, in_switch = [], False, False
    for sign in text:
        if sign == '"':
            quoted, any_quote = not quoted, True
        elif quoted:
            word.append(sign)
        elif sign in delimiters:
            end()
        elif sign == "/":
            end()
            in_switch = True
        else:
            word.append(sign)
    end()
    return found, names


def wild(pattern):
    """A file name pattern with * and ?, as Windows understands it."""
    if pattern in ("*.*", ""):
        pattern = "*"
    text = re.escape(pattern).replace(r"\*", ".*").replace(r"\?", ".?")
    if pattern.endswith(".*"):
        text = re.escape(pattern[:-2]).replace(r"\*", ".*").replace(r"\?", ".?") + r"(\..*)?"
    elif pattern.endswith(".") and "*" in pattern:  # "*." means names without an extension
        text = re.escape(pattern[:-1]).replace(r"\*", r"[^.]*").replace(r"\?", "[^.]?")
    return re.compile(text + r"\Z", re.I | re.S)


def matches(name, everything=False, folders=False, hidden=False):
    """The files a name with * and ? stands for, sorted like Windows does."""
    path = paths.to_unix(name) if name else "."
    folder, last = os.path.split(path)
    if not any(s in last for s in "*?"):
        return [path] if os.path.lexists(path) else []
    try:
        names = os.listdir(folder or ".")
    except OSError:
        return []
    fits = wild(last).match
    found = []
    for n in sorted(names, key=str.lower):
        if fits(n) and (hidden or not n.startswith(".") or last.startswith(".")):
            full = os.path.join(folder, n)
            if everything or os.path.isdir(full) == folders:
                found.append(full)
    return found


def as_shown(path, like=""):
    """A found file, written the way the person wrote the folder in front of it."""
    if not like:
        return path
    head = re.match(r"(.*[\\/:])?", like, re.S)[0]
    return head + os.path.basename(path)


def fail(text, code=1):
    err(text + "\n")
    return code


# ---------------------------------------------------------------- running

class Shell:
    def __init__(self, commands, tools, interactive=False):
        self.commands, self.tools, self.interactive = commands, tools, interactive
        self.names = Names(os.environ)
        self.last = 0  # what the last command gave back. ERRORLEVEL can be older.
        self.errorlevel, self.echo, self.delayed = 0, True, False
        self.saved, self.folders, self.loops = [], [], {}
        self.batch, self.depth = None, 0
        self.previous = {}

    @property
    def errorlevel(self):
        return self.level

    @errorlevel.setter
    def errorlevel(self, code):
        self.level = self.last = code

    # --- variables ---
    def value(self, name):
        found = self.names.get(name)
        if found is not None:
            return found
        name = name.upper()
        now = time.localtime()
        special = {
            "CD": lambda: paths.to_windows(os.getcwd()), "ERRORLEVEL": lambda: str(self.errorlevel), "RANDOM": lambda: str(int.from_bytes(os.urandom(2), "big") >> 1),
            "DATE": lambda: time.strftime("%a %m/%d/%Y", now), "TIME": lambda: f"{now.tm_hour:2d}:{now.tm_min:02d}:{now.tm_sec:02d}.{int(time.time() * 100) % 100:02d}",
            "CMDEXTVERSION": lambda: "2", "CMDCMDLINE": lambda: "cmd", "HIGHESTNUMANODENUMBER": lambda: "0"}
        if name in special:
            return special[name]()
        return windows_names().get(name)

    def everything(self):
        shown = {k: v for k, v in windows_names().items() if k not in self.names}
        shown.update(self.names.written())
        return shown

    def cut(self, name, value):
        """%NAME:~1,3% and %NAME:old=new%"""
        part = re.match(r"~\s*(-?\d*)\s*(?:,\s*(-?\d*))?\Z", name)
        if part:
            start = int(part[1] or 0)
            start = max(0, len(value) + start) if start < 0 else start
            if part[2] in (None, ""):
                return value[start:]
            length = int(part[2])
            return value[start:max(start, len(value) + length)] if length < 0 else value[start:start + length]
        old, sign, new = name.partition("=")
        if not sign or not old:
            return None
        if old.startswith("*"):
            at = value.lower().find(old[1:].lower())
            return value if at < 0 or len(old) < 2 else new + value[at + len(old) - 1:]
        return re.sub(re.escape(old), lambda m: new, value, flags=re.I)

    def fill(self, name):
        """The value for %name% or !name!, or None when there is none."""
        value = self.value(name)
        if value is not None or ":" not in name:
            return value
        base, _, how = name.partition(":")
        value = self.value(base)
        return None if value is None else self.cut(how, value)

    def percent(self, text, batch=None):
        """Fills in %1, %~dp0 and %NAME% while a line is read."""
        batch = self.batch if batch is None else batch
        if "%" not in text:
            return text
        result, at = [], 0
        while at < len(text):
            sign = text[at]
            if sign != "%":
                result.append(sign)
                at += 1
                continue
            if batch:
                if text[at + 1:at + 2] == "%":
                    result.append("%")
                    at += 2
                    continue
                if text[at + 1:at + 2] == "*":
                    result.append(batch.all_words())
                    at += 2
                    continue
                word = re.match(r"%(~[fdpnxsatzFDPNXSATZ]*(?:\$\w+:)?)?([0-9])", text[at:])
                if word:
                    result.append(self.describe(batch.word(int(word[2])), word[1][1:]) if word[1] else batch.word(int(word[2])))
                    at += word.end()
                    continue
            end = text.find("%", at + 1)
            if end < 0:
                if not batch:
                    result.append(text[at:])
                else:
                    result.append(text[at + 1:])
                break
            name = text[at + 1:end]
            value = self.fill(name) if name else None
            if value is not None:
                result.append(value)
                at = end + 1
            elif batch:
                colon = name.find(":")
                if colon > 0 and self.value(name[:colon]) is None:
                    result.append(name[colon + 1:])  # what Windows leaves of %gone:a=b%
                at = end + 1
            else:
                result.append("%")
                at += 1
        return "".join(result)

    def late(self, text):
        """Fills in FOR variables and !NAME! just before a command runs."""
        if self.loops and "%" in text:
            def loop(match):
                how, name = match[1] or "", match[2]
                if match[1] is None:
                    return self.loops.get(name, match[0])
                # The longest run of letters that still ends in a variable
                letters = how[1:] + name + match[3]
                for size in range(len(letters), 0, -1):
                    if letters[size - 1] in self.loops and re.fullmatch(r"[fdpnxsatz]*(\$\w+:)?", letters[:size - 1], re.I):
                        return self.describe(self.loops[letters[size - 1]], letters[:size - 1]) + letters[size:]
                return match[0]
            text = re.sub(r"%(~[fdpnxsatzFDPNXSATZ]*(?:\$\w+:)?)([\w?@\[\]])(\w*)|%()([^\s%~])", lambda m: loop(m) if m[1] is not None else self.loops.get(m[5], m[0]), text)
        if self.delayed and "!" in text:
            def named(match):
                value = self.fill(match[1])
                return "" if value is None else value
            text = re.sub(r"!([^!\n]+)!", named, text)
        return text

    def describe(self, word, how):
        """%~dpnx1 and its relatives."""
        word = word[1:-1] if len(word) > 1 and word[0] == word[-1] == '"' else word.strip('"')
        how = how.lower()
        if not how:
            return word
        search = re.search(r"\$(\w+):", how)
        if search:
            for folder in re.split("[;:]", self.value(search[1]) or ""):
                if word and os.path.exists(os.path.join(folder, word)):
                    word = os.path.join(folder, word)
                    break
            else:
                return ""
            how = how.replace(search[0], "") or "f"
        if not word:
            return ""
        path = paths.to_unix(word)
        full = paths.to_windows(path)
        if full.startswith("smb:"):
            full = word
        parts = []
        try:
            info = os.stat(path)
        except OSError:
            info = None
        if "a" in how:
            if info:
                parts.append(("d" if os.path.isdir(path) else "-") + ("-" if os.access(path, os.W_OK) else "r") + "a" * (not os.path.isdir(path)) + "-" * (os.path.isdir(path)) + ("h" if os.path.basename(path).startswith(".") else "-") + "-" * 7)
        if "t" in how and info:
            parts.append(time.strftime("%m/%d/%Y %I:%M %p", time.localtime(info.st_mtime)))
        if "z" in how and info:
            parts.append(str(info.st_size))
        folder, _, last = full.rpartition("\\")
        stem, dot, ending = last.rpartition(".")
        if not dot:
            stem, ending = last, ""
        name = ""
        if "f" in how or not set(how) & set("dpnx"):
            name = full if "f" in how or "s" in how else ""
        else:
            name += full[:2] if "d" in how else ""
            name += folder[2:] + "\\" if "p" in how else ""
            name += stem if "n" in how else ""
            name += dot + ending if "x" in how else ""
        return " ".join([*parts, name] if name else parts)

    # --- running ---
    def execute(self, line):
        """One line, typed by a person."""
        self.parse_and_run(Parser(self.percent(line), None))
        return self.errorlevel

    def parse_and_run(self, parser):
        try:
            node = parser.line()
        except Bad as problem:
            self.errorlevel = fail(f"{problem} was unexpected at this time." if str(problem).strip() else "The syntax of the command is incorrect.", 255 if self.batch else 1)
            if self.batch:
                raise Leave() from None
            return
        if node is not None:
            if self.batch and self.echo and not getattr(node, "quiet", False):
                out(f"\n{self.prompt()}{parser.text.strip()} \n")
            self.run(node)

    def prompt(self):
        here = paths.to_windows(os.getcwd())
        signs = {"P": here, "G": ">", "L": "<", "B": "|", "Q": "=", "D": self.value("DATE"), "T": self.value("TIME"), "N": here[:1], "S": " ", "A": "&", "C": "(", "F": ")", "_": "\n", "$": "$", "E": "\x1b", "H": "\b", "V": "MaxOS"}
        return re.sub(r"\$(.)", lambda m: signs.get(m[1].upper(), ""), self.names.get("PROMPT") or "$P$G")

    def run(self, node):
        saved = self.redirect(node.redirects) if node.redirects else []
        if saved is None:
            self.errorlevel = 1
            return
        try:
            if isinstance(node, Command):
                self.command(node)
            elif isinstance(node, Block):
                for item in node.items:
                    self.run(item)
            elif isinstance(node, Two):
                self.two(node)
            elif isinstance(node, If):
                chosen = node.then if self.true(node) != node.negate else node.otherwise
                if chosen is not None:
                    self.run(chosen)
            elif isinstance(node, For):
                self.loop(node)
        finally:
            for number, copy in reversed(saved):
                if copy is None:
                    os.close(number)
                else:
                    os.dup2(copy, number)
                    os.close(copy)

    def redirect(self, wanted):
        saved = []
        for number, how, target in wanted:
            try:
                copy = os.dup(number)
                os.set_inheritable(copy, False)
            except OSError:
                copy = None
            saved.append((number, copy))
            if how == "&":
                try:
                    os.dup2(target, number)
                except OSError:
                    pass
                continue
            name = self.late(target).strip('"')
            path = "/dev/null" if name.lower().rstrip(":") == "nul" else "/dev/tty" if name.lower().rstrip(":") == "con" else paths.reachable(paths.to_unix(name))
            try:
                file = os.open(path, os.O_RDONLY if how == "<" else os.O_WRONLY | os.O_CREAT | (os.O_APPEND if how == ">>" else os.O_TRUNC), 0o644)
            except OSError as problem:
                for n, c in reversed(saved):
                    if c is not None:
                        os.dup2(c, n)
                        os.close(c)
                fail("The system cannot find the file specified." if how == "<" and isinstance(problem, FileNotFoundError)
                     else "The system cannot find the path specified." if isinstance(problem, FileNotFoundError) else "Access is denied.")
                return None
            os.dup2(file, number)
            os.close(file)
        return saved

    def two(self, node):
        if node.how == "|":
            self.pipe(node)
            return
        self.run(node.first)
        if node.how == "&" or (node.how == "&&") == (self.last == 0):
            self.run(node.second)

    def pipe(self, node):
        """Both sides run on their own, as on Windows: they can't change variables."""
        read, write = os.pipe()
        children = []
        for part, mine, to in ((node.first, write, 1), (node.second, read, 0)):
            child = os.fork()
            if child == 0:
                os.dup2(mine, to)
                os.close(read)
                os.close(write)
                code = 1
                try:
                    self.interactive = False
                    self.run(part)
                    code = self.errorlevel
                except Exit as leave:
                    code = leave.args[0]
                except (Leave, Goto):
                    code = self.errorlevel
                except KeyboardInterrupt:
                    code = 130
                except Exception as problem:  # noqa: BLE001
                    err(f"{problem}\n")
                finally:
                    os._exit(code if 0 <= (code or 0) <= 255 else 1)
            children.append(child)
        os.close(read)
        os.close(write)
        for child in children:
            code = wait(child)
        self.errorlevel = code

    def true(self, node):
        kind, *words = node.test
        words = [self.late(w) for w in words]
        if kind == "exist":
            name = words[0].strip('"')
            if name.lower().endswith("\\nul"):
                return os.path.isdir(paths.to_unix(name[:-4]))
            return bool(matches(name.rstrip("\\") or name, everything=True, hidden=True)) and (not name.endswith("\\") or os.path.isdir(paths.to_unix(name)))
        if kind == "defined":
            return self.value(words[0].strip('"')) is not None
        if kind == "errorlevel":
            return self.errorlevel >= int(words[0] or 0)
        if kind == "cmdextversion":
            return 2 >= int(words[0] or 0)
        a, b = words
        if node.small:
            a, b = a.lower(), b.lower()
        if kind == "==":
            return a == b
        try:
            a, b = int(a, 0), int(b, 0)
        except ValueError:
            a, b = a.lower(), b.lower()
        return {"equ": a == b, "neq": a != b, "lss": a < b, "leq": a <= b, "gtr": a > b, "geq": a >= b}[kind]

    # --- FOR ---
    def loop(self, node):
        before = self.loops
        try:
            for values in self.loop_values(node, self.late(node.items)):
                self.loops = {**before, **values}
                self.run(node.body)
        finally:
            self.loops = before

    def loop_values(self, node, items):
        name = node.name
        if node.kind == "l":
            numbers = [number(n) for n in re.split(r"[\s,;=]+", items.strip()) if n] + [0, 0, 0]
            at, step, end = numbers[:3]
            while (step >= 0 and at <= end) or (step < 0 and at >= end):
                yield {name: str(at)}
                at += step
            return
        if node.kind == "f":
            yield from self.loop_text(node, items)
            return
        words = [('"' + w + '"' if quoted else w) for w, quoted in split(items, " \t,;=")]
        if node.kind == "r":
            top = paths.to_unix(self.late(node.option).strip('"')) if node.option else os.getcwd()
            for folder, inside, _ in os.walk(top):
                inside.sort(key=str.lower)
                shown = paths.to_windows(folder).rstrip("\\") + "\\"
                for word in words:
                    word = word.strip('"')
                    if any(s in word for s in "*?"):
                        for file in matches(os.path.join(folder, word)):
                            yield {name: shown + os.path.basename(file)}
                    else:
                        yield {name: shown + word}
            return
        for word in words:
            plain = word.strip('"')
            if any(s in plain for s in "*?"):
                for file in matches(plain, folders=node.kind == "d"):
                    yield {name: as_shown(file, plain)}
            else:
                yield {name: word}

    def loop_text(self, node, items):
        options = self.late(node.option).strip('"')
        tokens, delims, end_of_line, skip, back = "1", " \t", ";", 0, False
        found = re.search(r"delims=(.*?)(?=\s+(?:tokens|eol|skip|usebackq)\b|\Z)", options, re.I | re.S)
        if found:
            delims = found[1]
            options = options.replace(found[0], "")
        found = re.search(r"eol=(.?)", options, re.I)
        if found:
            end_of_line = found[1]
            options = options.replace(found[0], "")
        found = re.search(r"tokens=(\S+)", options, re.I)
        if found:
            tokens = found[1]
        found = re.search(r"skip=(\w+)", options, re.I)
        if found:
            skip = number(found[1])
        back = "usebackq" in options.lower()
        text, items = [], items.strip()
        quote = ("'", '"') if not back else ("`", "'")
        if len(items) > 1 and items[0] == items[-1] == quote[0]:  # what a command prints
            text = self.printed(items[1:-1]).split("\n")
        elif len(items) > 1 and items[0] == items[-1] == quote[1]:  # the words themselves
            text = [items[1:-1]]
        else:
            for word, _ in split(items):
                path = paths.to_unix(word)
                try:
                    text += lines_of(path)
                except OSError:
                    err(f"The system cannot find the file {word}.\n")
                    self.errorlevel = 1
                    return
        wanted, rest = [], False
        for part in tokens.split(","):
            if part.endswith("*"):
                rest = True
                part = part[:-1]
            low, sign, high = part.partition("-")
            if low:
                wanted += range(int(low), int(high or low) + 1)
        names = [chr(ord(node.name) + n) for n in range(len(wanted) + rest)]
        for line in text[skip:]:
            if not line or (end_of_line and line.startswith(end_of_line)):
                continue
            words, at, ends = [], 0, []
            while at < len(line):
                while at < len(line) and line[at] in delims:
                    at += 1
                if at >= len(line):
                    break
                start = at
                while at < len(line) and line[at] not in delims:
                    at += 1
                words.append(line[start:at])
                ends.append(start)
            values = [words[n - 1] if 0 < n <= len(words) else "" for n in wanted]
            if rest:
                last = max(wanted, default=0)
                values.append(line[ends[last]:] if last < len(ends) else "")
            if any(values):
                yield dict(zip(names, values))

    def printed(self, command):
        read, write = os.pipe()
        child = os.fork()
        if child == 0:
            os.dup2(write, 1)
            os.close(read)
            os.close(write)
            code = 1
            try:
                self.batch, self.interactive = None, False
                self.execute(command)
                code = self.errorlevel
            except (Exit, Leave, Goto):
                code = self.errorlevel
            except KeyboardInterrupt:
                code = 130
            finally:
                os._exit(code if 0 <= (code or 0) <= 255 else 1)
        os.close(write)
        with os.fdopen(read, "rb") as f:
            text = f.read()
        self.errorlevel = wait(child)
        return text.decode("utf-8", "surrogateescape").replace("\r\n", "\n")

    # --- one command ---
    def command(self, node):
        text = self.late(node.text)
        if not text.strip():
            return
        name, rest = self.first_word(text)
        self.dispatch(name, rest, text)

    def first_word(self, text):
        text = text.lstrip(BLANK)
        inner = re.match(r"([A-Za-z]+)(?=[\\/.:,;=+(\[\]\s]|\Z)", text)
        if inner and inner[1].lower() in self.commands:
            after = text[inner.end():]
            path = split(text)[0][0]
            # "echo.exe" and "dir\file" are names of files, if there is such a file
            if not after[:1] in ("\\", ".", ":") or inner[1].lower() in ("echo", "cd", "chdir") or not os.path.lexists(paths.to_unix(path)):
                return inner[1], after
        quoted, end = False, len(text)
        for i, sign in enumerate(text):
            if sign == '"':
                quoted = not quoted
            elif not quoted and sign in " \t,;=":
                end = i
                break
        name, rest = text[:end], text[end:]
        slash = re.match(r"([\w.-]+)(/.*)", name)  # tasklist/v
        if slash and '"' not in name and slash[1].lower().removesuffix(".exe") in self.tools:
            name, rest = slash[1], slash[2] + rest
        return name.strip('"'), rest

    def dispatch(self, name, rest, text, called=False):
        small = name.lower()
        if small == "win" and rest.strip():  # the prefix of the terminal, inside a pipeline
            first = re.match(r'\s*("[^"]*"|[^\s/]+)', rest)
            if first:
                self.dispatch(first[1].strip('"'), rest[first.end():], text, called)
                return
        if "/?" in rest and "/?" in rest.split() and small not in ("echo", "rem") and (small in self.commands or small in self.tools):
            self.errorlevel = self.tools["help"](self, " " + small) if small in self.commands or not self.find_program(name) else 0
            return
        if small in self.commands:
            self.last = 0
            code = self.commands[small](self, rest)
            if code is not None:
                self.errorlevel = code
            return
        if re.fullmatch(r"[A-Za-z]:", name):
            self.errorlevel = self.commands["cd"](self, " /d " + self.previous.get(name.upper(), name + "\\"))
            return
        found = self.find_program(name)
        if found:
            self.start_file(found, rest, called)
            return
        plain = re.sub(r"\.(exe|com)\Z", "", small)
        if plain in self.tools:
            self.errorlevel = self.tools[plain](self, rest) or 0
            return
        self.errorlevel = self.commands["unknown"](self, name, rest)

    def find_program(self, name):
        """A program or batch file: the current folder comes first, as on Windows."""
        endings = ("", ".com", ".exe", ".bat", ".cmd", ".ps1")
        if any(s in name for s in "\\/:"):
            path = paths.to_unix(name)
            for ending in endings:
                file = path if not ending else paths.match_case(path + ending)
                if os.path.isfile(file):
                    return os.path.abspath(file)
            return None
        has_ending = re.search(r"\.\w{1,8}\Z", name)
        for ending in endings:
            file = paths.match_case(os.path.join(os.getcwd(), name + ending))
            if os.path.isfile(file) and (ending or (has_ending and not re.search(r"\.(com|exe)\Z", name, re.I) or os.path.isfile(file) and has_ending)):
                return file
        if name.lower() in self.tools and name.lower() not in PREFER_LINUX:
            return None
        for folder in (self.names.get("PATH") or "").split(":"):
            for ending in endings:
                file = os.path.join(folder, name + ending)
                if os.path.isfile(file) and (os.access(file, os.X_OK) or ending) and not folder.endswith("/winbin"):
                    return file
        return None

    def start_file(self, path, rest, called=False):
        small = path.lower()
        if small.endswith((".bat", ".cmd")):
            self.run_batch(path, rest)
            if not called and self.batch:  # without CALL the first file ends here
                raise Leave()
            return
        if small.endswith(".ps1"):
            self.errorlevel = self.spawn(["maxsh", path, *self.words_for_linux(rest)])
        elif small.endswith((".exe", ".com", ".msi", ".lnk")) and first_bytes(path, 2) != b"\x7fE":
            how = "open" if small.endswith((".msi", ".lnk")) else "run"
            self.errorlevel = self.spawn(["maxos-wine", how, path, *[w for w, _ in split(rest)]])
        elif os.access(path, os.X_OK):
            self.errorlevel = self.spawn([path, *self.words_for_linux(rest)], os.path.basename(path))
        else:
            self.errorlevel = self.spawn(["maxos-open", path])

    def words_for_linux(self, rest):
        """Linux programs get real paths, and names with * and ? filled in."""
        words = []
        for word, quoted in split(rest):
            if paths.is_windows(word):
                word = paths.reachable(paths.to_unix(word))
            if not quoted and any(s in word for s in "*?"):
                found = matches(word, everything=True)
                if found:
                    words += found
                    continue
            words.append(word)
        return words

    def spawn(self, command, name=None, wait_for_it=True):
        environment = {k: v for k, v in self.names.written().items()}
        for old in ("PATH", "HOME", "USER"):
            if old in self.names:
                environment.pop(self.names.keys_as_written[old], None)
                environment[old] = self.names[old]
        child = os.fork()
        if child == 0:
            try:
                signal.signal(signal.SIGINT, signal.SIG_DFL)
                signal.signal(signal.SIGPIPE, signal.SIG_DFL)
                if not wait_for_it:
                    os.setsid()
                    null = os.open("/dev/null", os.O_RDWR)
                    for n in (0, 1, 2):
                        os.dup2(null, n)
                os.environ["PATH"] = environment.get("PATH", os.defpath)
                os.execvpe(command[0], [name or command[0], *command[1:]], environment)
            except FileNotFoundError:
                err(f"{command[0]} is not installed.\n")
                os._exit(127)
            except OSError as problem:
                err(f"{command[0]}: {problem.strerror}\n")
                os._exit(126)
        return wait(child) if wait_for_it else 0

    # --- batch files ---
    def run_batch(self, path, rest, start=0, lines=None):
        if self.depth > 200:
            err("Too many batch files call each other.\n")
            raise Exit(1)
        outer, loops = self.batch, self.loops
        batch = Batch(path, rest, lines_of(path) if lines is None else lines, start)
        self.batch, self.depth, level = batch, self.depth + 1, len(self.saved)
        self.loops = {}
        try:
            while batch.at < len(batch.lines):
                line = batch.lines[batch.at]
                batch.at += 1
                if re.match(r"[\s,;=]*:", line) or not line.strip():
                    continue
                try:
                    self.parse_and_run(Parser(self.percent(line), lambda: self.next_line(batch)))
                except Goto as to:
                    if to.args[0] == "eof":
                        break
                    batch.at = self.find_label(batch, to.args[0])
        except Leave:
            pass
        finally:
            while len(self.saved) > level:
                self.names, self.delayed, here = self.saved.pop()
                move_to(here)
            self.batch, self.loops, self.depth = outer, loops, self.depth - 1

    def next_line(self, batch):
        if batch.at >= len(batch.lines):
            return None
        batch.at += 1
        return self.percent(batch.lines[batch.at - 1])

    def find_label(self, batch, label):
        for at in [*range(batch.at, len(batch.lines)), *range(batch.at)]:
            found = re.match(r"[\s,;=]*:\s*([^\s:+,;=&|<>]+)", batch.lines[at])
            if found and found[1].lower() == label:
                return at + 1
        err(f"The system cannot find the batch label specified - {label}\n")
        self.errorlevel = 1
        raise Leave()


class Batch:
    def __init__(self, path, rest, lines, at):
        self.path, self.lines, self.at = path, lines, at
        self.text = rest
        self.words = [paths.to_windows(path) if os.path.isabs(path) else path] + self.take_apart(rest)

    @staticmethod
    def take_apart(rest):
        """The words of a batch file keep their quotes."""
        words, word, quoted = [], [], False
        for sign in rest:
            if sign == '"':
                quoted = not quoted
            if sign in BLANK and not quoted:
                if word:
                    words.append("".join(word))
                word = []
            else:
                word.append(sign)
        return words + ["".join(word)] if word else words

    def word(self, n):
        return self.words[n] if n < len(self.words) else ""

    def all_words(self):
        return self.text.strip()


# Programs that both systems have and that do the same
PREFER_LINUX = {"curl", "tar", "ssh", "scp", "sftp", "nslookup", "ssh-keygen", "ftp", "telnet", "python", "git", "node"}
_windows = None


def windows_names():
    """The variables that every Windows has, for MaxOS."""
    global _windows
    if _windows is None:
        user, host = paths.USER, os.uname().nodename.split(".")[0].upper()
        home = "C:\\Users\\" + user
        _windows = {
            "ALLUSERSPROFILE": "C:\\ProgramData", "APPDATA": home + "\\AppData\\Roaming", "COMMONPROGRAMFILES": "C:\\Program Files\\Common Files", "COMPUTERNAME": host,
            "COMSPEC": "C:\\Windows\\system32\\cmd.exe", "HOMEDRIVE": "C:", "HOMEPATH": "\\Users\\" + user, "LOCALAPPDATA": home + "\\AppData\\Local", "LOGONSERVER": "\\\\" + host,
            "NUMBER_OF_PROCESSORS": str(os.cpu_count()), "OS": "Windows_NT", "PATHEXT": ".COM;.EXE;.BAT;.CMD;.PS1", "PROCESSOR_ARCHITECTURE": "AMD64", "PROGRAMDATA": "C:\\ProgramData",
            "PROGRAMFILES": "C:\\Program Files", "PROGRAMFILES(X86)": "C:\\Program Files (x86)", "PROMPT": "$P$G", "PUBLIC": "C:\\Users\\Public", "SESSIONNAME": "Console", "SYSTEMDRIVE": "C:",
            "SYSTEMROOT": "C:\\Windows", "TEMP": "C:\\Temp", "TMP": "C:\\Temp", "USERDOMAIN": host, "USERNAME": user, "USERPROFILE": home, "WINDIR": "C:\\Windows"}
    return _windows


def first_bytes(path, count):
    try:
        with open(path, "rb") as f:
            return f.read(count)
    except OSError:
        return b""


def move_to(folder):
    try:
        os.chdir(folder)
    except OSError:
        pass


def wait(child):
    pressed = 0.0
    while True:
        try:
            _, status = os.waitpid(child, 0)
            break
        except KeyboardInterrupt:
            pressed = time.monotonic()  # the program got it as well and decides itself
        except ChildProcessError:
            return 0
    if os.WIFSIGNALED(status):
        if os.WTERMSIG(status) == signal.SIGINT:
            raise KeyboardInterrupt
        return 128 + os.WTERMSIG(status)
    if pressed and time.monotonic() - pressed < 1:
        raise KeyboardInterrupt  # ping and others end by themselves then; a loop around them must end as well
    return os.WEXITSTATUS(status)


def number(text):
    """A number as SET /A reads it: 12, 0x1F or 017."""
    text = text.strip()
    sign, text = (-1, text[1:]) if text[:1] == "-" else (1, text.lstrip("+"))
    try:
        if text.lower().startswith("0x"):
            return sign * int(text, 16)
        if len(text) > 1 and text.startswith("0"):
            return sign * int(text, 8)
        return sign * int(re.match(r"\d*", text)[0] or 0)
    except ValueError:
        raise Bad(text) from None


def quoted(text):
    return "'" + text.replace("'", "'\\''") + "'"


def leave_state(shell, path, before, folder):
    """Hands the folder and changed variables back to the terminal, as Bash commands."""
    lines = []
    here = os.getcwd()
    if here != folder:
        lines.append(f"cd -- {quoted(here)}")
    now = shell.names.written()
    for key, value in now.items():
        if before.get(key) != value and re.fullmatch(r"[A-Za-z_]\w*", key):
            lines.append(f"export {key}={quoted(value)}")
    for key in before:
        if key not in now and re.fullmatch(r"[A-Za-z_]\w*", key):
            lines.append(f"unset {key}")
    with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write("\n".join(lines))


def usage():
    sys.exit("maxcmd -c LINE | FILE [ARGUMENTS]")
