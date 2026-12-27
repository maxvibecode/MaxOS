#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Types into real MaxOS terminals and checks what happens: keys, blocks over several lines,
history, questions, script files, names that nobody knows.   terminal.py [PART OF A NAME...]"""
import os
import re
import shutil
import sys
import tempfile
import time
import traceback
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from type import KEYS, Terminal, plain  # noqa: E402

CASES = []


def case(function):
    CASES.append(function.__name__)
    return function


def need(text, *parts):
    for part in parts:
        if not re.search(part, text):
            raise AssertionError(f"{part!r} is missing in:\n{text}")


def free(text, *parts):
    for part in parts:
        if re.search(part, text):
            raise AssertionError(f"{part!r} should not be in:\n{text}")


def press(t, name):
    os.write(t.fd, KEYS[name].encode())


def interrupted(t, line, key, after=1.2, limit=6):
    os.write(t.fd, line.encode() + b"\r")
    t.pause(after)
    start = time.time()
    press(t, key)
    text = plain(t.read(limit))
    return text, time.time() - start


@case
def ctrl_c_bash(t):
    text, took = interrupted(t, "sleep 30", "ctrl-c", 0.5)
    assert took < 2, f"it took {took:.1f} s; on the screen: {text[-300:]!r}"
    need(t.line("echo $?"), "130")


@case
def ctrl_c_powershell(t):
    t.line("Get-Date | Out-Null")
    text, took = interrupted(t, "Start-Sleep 30", "ctrl-c")
    assert took < 3, f"it took {took:.1f} s; on the screen: {text[-300:]!r}"
    need(t.line("(1..3 | Measure-Object -Sum).Sum"), "6")
    need(t.line("echo bash-$((2+3))"), "bash-5")


@case
def ctrl_c_program_in_powershell(t):
    text, took = interrupted(t, "$x = 1; sleep 30; Write-Output after", "ctrl-c", 2)
    assert took < 3, f"it took {took:.1f} s; on the screen: {text[-300:]!r}"
    need(t.line("Write-Output \"x is $x\""), "x is 1")


@case
def ctrl_c_command_prompt(t):
    text, took = interrupted(t, "for /l %i in (1,1,100000) do @ping -n 2 127.0.0.1 >nul", "ctrl-c")
    assert took < 3, f"it took {took:.1f} s; on the screen: {text[-300:]!r}"
    need(t.line("ver"), "MaxOS")


@case
def ctrl_z(t):
    text, took = interrupted(t, "sleep 31", "ctrl-z", 0.5)
    need(text, "Stopped")
    need(t.line("jobs"), "sleep 31")
    t.line("kill %1; wait 2>/dev/null")


@case
def ctrl_z_powershell(t):
    t.line("Get-Date | Out-Null")
    os.write(t.fd, b"Start-Sleep 2; Write-Output woke\r")
    t.pause(0.8)
    press(t, "ctrl-z")
    need(plain(t.read(8)), "woke")
    need(t.line("echo still-$((1+1))"), "still-2")


@case
def block_bash(t):
    os.write(t.fd, b"for i in a b; do\r")
    t.pause(0.3)
    os.write(t.fd, b"echo item-$i\r")
    t.pause(0.2)
    need(t.line("done"), "item-a\n", "item-b")


@case
def block_powershell(t):
    os.write(t.fd, b"foreach ($i in 1..2) {\r")
    t.pause(0.4)
    os.write(t.fd, b"  Write-Output \"part $i\"\r")
    t.pause(0.3)
    need(t.line("}"), "part 1", "part 2")


@case
def function_powershell(t):
    t.line("function Get-Double($n) { $n * 2 }")
    need(t.line("Get-Double 21"), "42")


@case
def paste_several_lines(t):
    os.write(t.fd, b"\033[200~echo one\necho two\033[201~\r")
    need(plain(t.read(5)), "one\n", "two")


@case
def history_up(t):
    t.line("Get-Date -Format yyyy")
    t.line("dir /b")
    press(t, "up")
    text = t.pause(0.3)
    need(text, r"dir /b")
    press(t, "up")
    text = t.pause(0.3)
    need(text, r"Get-Date -Format yyyy|Get-Date")
    need(plain(t.line("")), r"^\s*20\d\d")


@case
def history_bang(t):
    t.line("Write-Output bang-test")
    need(t.line("!!"), "bang-test")
    need(t.line("history 3"), "Write-Output bang-test")


@case
def read_host(t):
    os.write(t.fd, b"$n = Read-Host 'Your name'; Write-Output \"Hello $n\"\r")
    t.pause(2.2)
    need(t.line("Robin"), "Hello Robin")


@case
def set_p(t):
    os.write(t.fd, b"set /p N=Name: && echo Hi %N%\r")
    t.pause(0.8)
    need(t.line("Kim"), "Hi|N")
    need(t.line("echo $N"), "Kim")


@case
def full_screen_program(t):
    t.line("seq 1 500 > numbers.txt")
    os.write(t.fd, b"less numbers.txt\r")
    t.pause(0.6)
    os.write(t.fd, b"q")
    t.read(4)
    need(t.line("echo back"), "back")
    os.write(t.fd, b"Get-Content numbers.txt | less\r")
    t.pause(2.2)
    os.write(t.fd, b"q")
    t.read(4)
    need(t.line("Write-Output again"), "again")


@case
def hint_find(t):
    t.line("echo some text > a.txt")
    text = t.line('find "text" a.txt')
    need(text, "win find")
    need(t.line('win find "text" a.txt'), "A.TXT", "some text")
    need(t.line('find . -name a.txt'), r"\./a\.txt")


@case
def names_nobody_knows(t):
    need(t.line("gerp root /etc/passwd"), "Did you mean", "grep")
    need(t.line("inkscape --version"), "app install inkscape")
    need(t.line("slmgr /ato"), "MaxOS")
    need(t.line("Get-Nonsense"), "Get-Nonsense")
    need(t.line("qwzx"), "app search")


@case
def script_files(t):
    with open("a.ps1", "w") as f:
        f.write("param($who = 'nobody')\nWrite-Output \"ps1 $who\"\n")
    with open("b.bat", "w", newline="") as f:
        f.write("@echo off\r\necho bat %1\r\nset FROMBAT=yes\r\nexit /b 3\r\n")
    with open("c.sh", "w") as f:
        f.write("#!/bin/bash\necho \"sh $1\"\n")
    os.chmod("c.sh", 0o755)
    need(t.line("./a.ps1 Ada"), "ps1 Ada")
    need(t.line(".\\a.ps1 Ada"), "ps1 Ada")
    need(t.line("b.bat Ada"), "bat Ada")
    need(t.line("echo $? $FROMBAT"), "3 yes")
    need(t.line(".\\b.bat Ada"), "bat Ada")
    need(t.line("./b.bat Ada"), "bat Ada")
    need(t.line("./c.sh Ada"), "sh Ada")
    need(t.line("bash c.sh Ada"), "sh Ada")
    need(t.line("maxsh a.ps1 Eve; maxsh b.bat Eve; maxsh c.sh Eve"), "ps1 Eve", "bat Eve", "sh Eve")
    need(t.line("powershell -File a.ps1 Eve"), "ps1 Eve")
    need(t.line("cmd /c b.bat Eve"), "bat Eve")


@case
def lines_of_scripts(t):
    need(t.line("maxsh -c 'Get-Date -Format yyyy'"), r"20\d\d")
    need(t.line("maxsh -c 'dir /b && echo %USERNAME%'"), r"\w+")
    need(t.line("maxsh -c 'echo $((40+2))'"), "42")
    need(t.line("maxsh -p '6*7'"), "42")
    need(t.line("maxsh -w 'echo %OS%'"), "Windows_NT|MaxOS")
    need(t.line("sh -c 'ipconfig | grep -c .'"), r"\d+")


@case
def windows_folders(t):
    need(t.line("cd C:\\Users && pwd"), "/home")
    need(t.line("cd C:\\Temp; pwd"), "/tmp")
    need(t.line("cd %USERPROFILE%"), "")
    need(t.line("pwd"), os.path.expanduser("~"))
    need(t.line("ls -d C:\\Users"), "/home|C:")
    need(t.line("Get-ChildItem C:\\ | Select-Object -ExpandProperty Name"), "Users")


@case
def window_size(t):
    t.line("Get-Date | Out-Null")
    t.size(97, 33)
    need(t.line("$Host.UI.RawUI.WindowSize.Width"), "97")
    need(t.line("tput cols"), "97")


@case
def everything_ends(t):
    need(t.line("$PID | Out-String"), r"\d+")
    pid = re.search(r"\d+", t.line("$PID | Out-String"))[0]
    assert os.path.exists(f"/proc/{pid}"), "PowerShell does not run"
    os.write(t.fd, b"exit\r")
    for _ in range(30):
        time.sleep(0.1)
        if not os.path.exists(f"/proc/{pid}"):
            return
    raise AssertionError("PowerShell is still running after exit")


@case
def variables_and_errors(t):
    t.line("WHO=Ada; export COLOR=blue")
    need(t.line("Write-Output \"$WHO likes $env:COLOR, $COLOR\""), "Ada likes blue, blue")
    t.line("$env:COLOR = 'green'; $list = 1,2,3")
    need(t.line("echo $COLOR"), "green")
    need(t.line("$list.Count"), "3")
    need(t.line("Get-Item /nothing/here"), "(?i)cannot find|does not exist")
    need(t.line("echo code $?"), "code 1")


@case
def plain_bash_from_bashrc(t):
    # What a terminal inside another program gets: "bash", which reads ~/.bashrc
    with open("rc", "w") as f:
        f.write("PS1='\\u@\\h:\\w\\$ '\n. /usr/share/maxos/shell/maxsh.bash\n")
    os.write(t.fd, b"exec bash --rcfile rc -i\r")
    t.read(6)
    need(t.line("tasklist | find /c \".\""), r"\d+")


def run(name):
    folder = tempfile.mkdtemp(prefix="maxsh-")
    os.chdir(folder)
    os.environ["HISTFILE"] = folder + "/history"
    start = time.time()
    t = Terminal()
    try:
        t.read(10)
        globals()[name](t)
        return name, "", time.time() - start
    except Exception as problem:
        return name, (str(problem) if isinstance(problem, AssertionError) else traceback.format_exc()), time.time() - start
    finally:
        t.close()
        os.chdir("/")
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    names = [c for c in CASES if len(sys.argv) < 2 or any(w in c for w in sys.argv[1:])]
    bad = 0
    with ProcessPoolExecutor(int(os.environ.get("JOBS", "4"))) as pool:
        for name, problem, took in pool.map(run, names):
            bad += bool(problem)
            print(("FAILED " if problem else "ok     ") + f"{name} ({took:.1f} s)" + ("\n" + "\n".join("         " + s for s in problem.splitlines()[:30]) if problem else ""), flush=True)
    print(f"{len(names) - bad} of {len(names)} passed")
    sys.exit(bool(bad))
