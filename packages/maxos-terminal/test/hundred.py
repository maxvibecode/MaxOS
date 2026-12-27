#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""50 Linux and 50 Windows commands, typed into the MaxOS terminal one after the other.

Run it on MaxOS as the person at the desktop:   hundred.py [--all]
Each line has to show what is written behind it. "--all" prints the output of every line."""
import os
import re
import shutil
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from type import Terminal  # noqa: E402

LINUX = [
    ("pwd", r"/hundred-"),
    ("ls -la /", r"total[\s\S]*\betc\b"),
    ("mkdir -p work/sub && cd work && pwd", r"/work$"),
    ("echo 'hello world' > a.txt; cat a.txt", r"^hello world"),
    ("cp a.txt b.txt && ls", r"a\.txt\s+b\.txt\s+sub"),
    ("mv b.txt c.txt; ls *.txt", r"a\.txt\s+c\.txt"),
    ("grep -n hello a.txt", r"1:hello world"),
    ("sed 's/world/MaxOS/' a.txt", r"^hello MaxOS"),
    ("awk '{print $2}' a.txt", r"^world"),
    ("find . -name '*.txt' | sort", r"\./a\.txt\n\./c\.txt"),
    ("printf 'b\\na\\nc\\n' | sort -r", r"c\nb\na"),
    ("wc -l a.txt", r"^1 a\.txt"),
    ("grep ^NAME= /etc/os-release", r"MaxOS"),
    ("head -n 1 /etc/passwd", r"^root:x:0:0"),
    ("tail -c 6 a.txt", r"world"),
    ("uname -sr", r"^Linux \d+\.\d+"),
    ("ip a", r"inet 127\.0\.0\.1"),
    ("ss -tuln", r"Netid"),
    ("ps aux | head -3", r"USER\s+PID"),
    ("top -bn1 | head -5", r"load average"),
    ("df -h /", r"Filesystem[\s\S]*%\s+/"),
    ("du -sh .", r"^\d[\d.,]*K?M?\s+\."),
    ("free -m", r"Mem:\s+\d+"),
    ("id -u", r"^\d+"),
    ("date +%Y", r"^20\d\d"),
    ("uptime", r"load average"),
    ("chmod 700 a.txt && stat -c %a a.txt", r"^700"),
    ("ln -s a.txt link && readlink link", r"^a\.txt"),
    ("tar czf x.tgz a.txt c.txt && tar tzf x.tgz", r"a\.txt\nc\.txt"),
    ("gzip -k a.txt && zcat a.txt.gz", r"^hello world"),
    ("zip -q x.zip a.txt && unzip -l x.zip", r"1 file"),
    ("curl --version | head -1", r"^curl \d"),
    ("ping -c 1 127.0.0.1", r"1 received"),
    ("systemctl is-active dbus", r"^active"),
    ("journalctl --user -n 1 --no-pager; echo read", r"read"),
    ("lsblk", r"NAME\s+MAJ:MIN"),
    ("lscpu | grep -c .", r"^\d{2}"),
    ("lspci | head -2", r"\d\d:\d\d\.\d"),
    ("mount | grep ' / '", r" on / type \w+"),
    ("export CITY=Paris; echo $CITY", r"^Paris"),
    ("for i in 1 2 3; do echo -n $i; done; echo", r"^123"),
    ("if [ -f a.txt ]; then echo yes; fi", r"^yes"),
    ("seq 5 | paste -sd+ | bc", r"^15"),
    ("echo $((6*7))", r"^42"),
    ("python3 -c 'print(2**10)'", r"^1024"),
    ("diff a.txt c.txt && echo same", r"^same"),
    ("sha256sum a.txt | cut -c1-8", r"^a948904f"),
    ("echo one two | xargs -n1 echo", r"one\ntwo"),
    ("which bash", r"/bin/bash"),
    ("history | tail -1", r"history \| tail -1"),
]

WINDOWS = [
    ("echo %CD%", r"hundred-"),
    ("md Work", r"^\s*$"),
    ("cd Work", r"^\s*$"),
    ("echo Hello from %USERNAME%> a.txt", r"^\s*$"),
    ("dir", r"Directory of[\s\S]*a\.txt[\s\S]*bytes free"),
    ("copy a.txt b.txt", r"1 file\(s\) copied"),
    ("ren b.txt c.txt && dir /b", r"a\.txt\nc\.txt"),
    ("win type c.txt", r"^Hello from \w+"),
    ('findstr /n Hello a.txt', r"1:Hello from"),
    ('win find "Hello" a.txt', r"---------- A\.TXT\nHello"),
    ("del c.txt", r"^\s*$"),
    ("if exist c.txt (echo there) else (echo gone)", r"^gone"),
    ("ipconfig", r"IP Configuration[\s\S]*(IPv4 Address|Media disconnected|adapter)"),
    ("ipconfig /all", r"Host Name"),
    ("tasklist", r"Image Name\s+PID"),
    ('tasklist | find /c "."', r"^\d+"),
    ("systeminfo", r"Host Name:[\s\S]*Total Physical Memory"),
    ("ver", r"MaxOS"),
    ("set CITY=Rome", r"^\s*$"),
    ("echo I like %CITY%", r"^I like Rome"),
    ("tree /f", r"a\.txt"),
    ("attrib a.txt", r"a\.txt"),
    ("xcopy a.txt sub\\ /y", r"1 File\(s\) copied"),
    ("robocopy . copy *.txt", r"Files :\s+1"),
    ("netstat -an", r"Proto.*Local Address"),
    ("ping -n 1 127.0.0.1", r"Reply from 127\.0\.0\.1.*TTL=[\s\S]*Received = 1"),
    ("net user", r"User accounts for"),
    ("sc query", r"SERVICE_NAME:"),
    ("schtasks", r"TaskName|INFO"),
    ("wmic cpu get name", r"^Name[\s\S]*\w"),
    ("taskkill /im nosuch.exe", r"not found"),
    ("where bash", r"bash"),
    ("for %i in (1 2 3) do @echo no. %i", r"no\. 1\nno\. 2\nno\. 3"),
    ("set /a 6*7", r"42"),
    ("vol C:", r"Volume"),
    ("Get-Process | Select-Object -First 3", r"\bId\b"),
    ("Get-ChildItem", r"a\.txt"),
    ("Get-Service | Select-Object -First 2", r"Status\s+Name"),
    ("Get-Date -Format yyyy", r"^20\d\d"),
    ("Get-Content a.txt", r"^Hello from"),
    ("Get-NetIPAddress -AddressFamily IPv4", r"127\.0\.0\.1"),
    ("Get-ComputerInfo | Select-Object OsName", r"MaxOS"),
    ("1..5 | ForEach-Object { $_ * 2 } | Measure-Object -Sum | Select-Object -ExpandProperty Sum", r"^30"),
    ("Test-Path C:\\Users", r"^True"),
    ("(Get-Item a.txt).Name", r"^a\.txt"),
    ("Compress-Archive a.txt a.zip -Force; Test-Path a.zip", r"True"),
    ("(Get-FileHash a.txt).Algorithm", r"^SHA256"),
    ("$x = @{ A = 1; B = 2 }; $x.Keys.Count", r"^2"),
    ("Get-Volume | Select-Object -First 1", r"DriveLetter|FileSystem"),
    ("Get-CimInstance Win32_OperatingSystem | Select-Object Caption", r"MaxOS"),
]

# The commands of the specification, mixed in one terminal, and what a wrong name does
MIXED = [
    ("ls", r"^\s*$"), ("dir", r"Directory of"), ("ip a", r"inet "), ("ipconfig", r"IP Configuration"), ("Get-Process | Select-Object -First 1", r"\bId\b"), ("tasklist", r"Image Name"),
    ("cd C:\\Users", r"^\s*$"), ("pwd", r"^/home"), ("sfc /?", r"\w"), ("bcdedit", r"(?i)maxos"), ("find /home -maxdepth 0", r"^/home"),
    # Names with two meanings: the words decide
    ("cd ~; mkdir -p two; printf 'Hello\\nzebra\\napple\\n' > two/word.txt", r"^\s*$"), ("type two\\word.txt", r"^Hello"), ("type two\\word.txt | find /i \"hello\"", r"^Hello\s*$"),
    ("sort /r two\\word.txt", r"^zebra\s+Hello\s+apple"), ("find /c /v \"\" two\\word.txt", r": 3"), ("find two -name 'w*'; rm -r two", r"^two/word.txt"),
]


def run(what):
    name, lines = what
    folder = tempfile.mkdtemp(prefix="hundred-")
    os.chdir(folder)
    os.environ["HISTFILE"] = folder + "/.history"
    t, rows = Terminal(), []
    try:
        t.read(15)
        for line, wanted in lines:
            start = time.time()
            text = t.line(line, 30)
            rows.append((line, bool(re.search(wanted, text.lstrip("\n"), re.M)), text, time.time() - start, wanted))
    finally:
        t.close()
        os.chdir("/")
        shutil.rmtree(folder, ignore_errors=True)
    return name, rows


if __name__ == "__main__":
    bad = 0
    with ProcessPoolExecutor(3) as pool:
        for name, rows in pool.map(run, (("Linux", LINUX), ("Windows", WINDOWS), ("Mixed", MIXED))):
            good = sum(r[1] for r in rows)
            bad += len(rows) - good
            print(f"== {name}: {good} of {len(rows)}, slowest " + ", ".join(f"{r[0][:28]} {r[3]:.1f} s" for r in sorted(rows, key=lambda r: -r[3])[:3]))
            for line, fine, text, took, wanted in rows:
                if not fine or "--all" in sys.argv:
                    print(("ok      " if fine else "FAILED  ") + line + ("" if fine else f"\n        wanted: {wanted}"))
                    print("\n".join("        | " + s for s in text.rstrip().splitlines()[:14]))
    sys.exit(bool(bad))
