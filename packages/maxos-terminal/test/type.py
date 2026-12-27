#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Types lines into a real MaxOS terminal and shows what appears.

  type.py [--time] [--raw] LINE...      the lines, each with Enter
A line may be  key:NAME  (up, ctrl-c, ctrl-z, tab, ctrl-d) or  wait:SECONDS .
"""
import fcntl
import os
import pty
import re
import select
import signal
import struct
import sys
import termios
import time

KEYS = {"up": "\033[A", "down": "\033[B", "ctrl-c": "\x03", "ctrl-z": "\x1a", "tab": "\t", "ctrl-d": "\x04", "enter": "\r", "esc": "\033"}
MARK = "❯\033[0m "


class Terminal:
    def __init__(self, command=("bash", "--rcfile", "/usr/share/maxos/shell/maxsh.bash", "-i"), width=150, height=50, env=None):
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.environ.update({"TERM": "xterm-256color", "COLUMNS": "", "LINES": "", **(env or {})})
            del os.environ["COLUMNS"], os.environ["LINES"]
            for name in (signal.SIGINT, signal.SIGQUIT):  # ignored when the test was started with "&"
                signal.signal(name, signal.SIG_DFL)
            os.execvp(command[0], command)
        self.size(width, height)
        self.all = ""

    def size(self, width, height):
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", height, width, 0, 0))

    def read(self, limit=20.0, until=MARK, quiet=0.06):
        """Reads until the prompt is there and nothing follows it."""
        text, end = b"", time.time() + limit
        while time.time() < end:
            ready = select.select([self.fd], [], [], quiet if until.encode() in text[-400:] else min(0.5, max(0, end - time.time())))[0]
            if ready:
                try:
                    part = os.read(self.fd, 65536)
                except OSError:
                    break
                if not part:
                    break
                if b"\033[6n" in part:  # PowerShell asks where the cursor is
                    os.write(self.fd, b"\033[10;1R")
                text += part
            elif until.encode() in text[-400:]:
                break
        else:
            text += "\n[nothing more for {} s]".format(limit).encode()
        got = text.decode(errors="replace")
        self.all += got
        return got

    def pause(self, seconds):
        """Waits like a person: the terminal goes on showing things and answering questions."""
        end, text = time.time() + seconds, b""
        while (left := end - time.time()) > 0:
            if select.select([self.fd], [], [], left)[0]:
                part = os.read(self.fd, 65536)
                if b"\033[6n" in part:
                    os.write(self.fd, b"\033[10;1R")
                text += part
        self.all += text.decode(errors="replace")
        return plain(text.decode(errors="replace"))

    def line(self, text, limit=20.0):
        """Types a line and gives back what the command printed."""
        os.write(self.fd, text.encode() + b"\r")
        return plain(self.read(limit), text)

    def key(self, name, limit=5.0):
        os.write(self.fd, KEYS[name].encode())
        return plain(self.read(limit))

    def close(self):
        os.close(self.fd)
        time.sleep(0.05)
        try:
            os.kill(self.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        os.waitpid(self.pid, 0)


def plain(text, typed=None):
    text = re.sub(r"\033\][^\a]*\a|\033\[[0-9;?]*[A-Za-z]|\033[()][0-9AB]|\033[=>]", "", text).replace("\r\n", "\n").replace("\r", "")
    lines = text.split("\n")
    if typed is not None and lines and typed.split("\n")[0][:20] in lines[0]:
        lines = lines[1:]
    if lines and "❯" in lines[-1]:
        lines = lines[:-1]
    return "\n".join(lines)


if __name__ == "__main__":
    words, timed, raw = sys.argv[1:], False, False
    while words and words[0] in ("--time", "--raw"):
        timed, raw = timed or words[0] == "--time", raw or words[0] == "--raw"
        words = words[1:]
    one = Terminal()
    began = time.time()
    one.read()
    if timed:
        print(f"[ready after {time.time() - began:.2f} s]")
    for word in words:
        began = time.time()
        if word.startswith("wait:"):
            time.sleep(float(word[5:]))
            continue
        before = len(one.all)
        got = one.key(word[4:]) if word.startswith("key:") else one.line(word)
        print(f"❯ {word}" + (f"   [{time.time() - began:.2f} s]" if timed else ""))
        print(repr(one.all[before:]) if raw else got)
    one.close()
