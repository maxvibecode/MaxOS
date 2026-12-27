# SPDX-License-Identifier: GPL-3.0-or-later
"""Windows commands about the computer, its programs and its services."""
import glob
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time

import maxos_paths as paths
from maxcmd.files import DENIED, NOT_FOUND, ask, commas, key, real
from maxcmd.help import MESSAGES, text_for
from maxcmd.shell import Exit, Shell, err, fail, first_bytes, matches, out, split, switches, wild

TABLE = "/usr/share/maxos/terminal/windows.tsv"
_table = None


def table():
    """What MaxOS knows about Windows commands: name -> (kind, text)"""
    global _table
    if _table is None:
        _table = {}
        try:
            with open(TABLE, encoding="utf-8") as f:
                for line in f:
                    parts = line.rstrip("\n").split("\t")
                    if len(parts) > 1 and not line.startswith("#"):
                        _table[parts[0].lower()] = (parts[1], parts[2] if len(parts) > 2 else "")
        except OSError:
            pass
    return _table


def get(*command, **options):
    """What a program prints, or "" when it does not work."""
    try:
        return subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, text=True, errors="replace", check=False, **options).stdout
    except OSError:
        return ""


def run(*command, quiet=False):
    try:
        return subprocess.run(command, check=False, stdout=subprocess.DEVNULL if quiet else None, stderr=subprocess.PIPE, text=True)
    except OSError as problem:
        return subprocess.CompletedProcess(command, 127, "", problem.strerror)


def data(*command):
    try:
        return json.loads(get(*command) or "[]")
    except ValueError:
        return []


def read(path, otherwise=""):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().strip("\0\n ")
    except OSError:
        return otherwise


def names_of(text):
    return [w for w, _ in split(text)]


# ---------------------------------------------------------------- help and what can't work

def explain(name):
    """Why a command can't work here and what does the same. True if there is an answer."""
    kind, text = table().get(name.lower() + "+") or table().get(name.lower(), ("", ""))
    if kind != "no":
        return False
    colors = os.isatty(2)
    first, _, rest = text.partition(" | ")
    err(f"{name}: {first}\n")
    for line in rest.split(" | ") if rest else []:
        command, sign, about = line.partition(" = ")
        if sign:
            err(f"  \x1b[1;36m{command}\x1b[0m  {about}\n" if colors else f"  {command}  {about}\n")
        else:
            err(f"  {line}\n")
    return True


def tool_explain(shell, text):
    name = (names_of(text) or [""])[0]
    return 1 if explain(name) else fail(f"'{name}' is not a command that MaxOS knows.")


def unknown(shell, name, rest):
    small = re.sub(r"\.(exe|com)\Z", "", name.lower())
    if explain(small):
        return 1
    kind, text = table().get(name.lower(), table().get(small, ("", "")))
    if kind == "open":
        shell.spawn(["maxos-open", "--run", (text or small) + rest], wait_for_it=False)
        return 0
    if re.fullmatch(r"[a-z]+-[a-z]\w*", small):
        return shell.spawn(["maxsh", "-p", name + rest])
    err(f"'{name}' is not recognized as an internal or external command,\noperable program or batch file.\n")
    if os.path.exists("/usr/lib/maxos/command-not-found") and shell.interactive:
        run("/usr/lib/maxos/command-not-found", name)
    return 9009


def tool_help(shell, text):
    names = names_of(text)
    if names:
        name = names[0].lower()
        if text_for(name):
            out(text_for(name) + "\n")
            return 0
        if explain(name):
            return 0
        if shell and (name in shell.tools or name in shell.commands):
            about = table().get(name, ("", ""))[1]
            out(f"{name.upper()}  works as on Windows.\n" if table().get(name, ("",))[0] != "win" or not about else f"{name.upper()}  {about}\n")
            return 0
        return fail(f"This command is not supported by the help utility.  Try \"{names[0]} --help\".")
    out("Command Prompt commands that work on MaxOS:\n\n")
    shown = sorted({n for n in [*(shell.commands if shell else ()), *(shell.tools if shell else ())] if n not in ("unknown", "explain", "facts", "break", "chdir", "erase", "mkdir", "rmdir", "rename")})
    room = shutil.get_terminal_size((80, 25)).columns
    across = max(1, room // 14)
    for i in range(0, len(shown), across):
        out("  " + "".join(n.upper().ljust(13) for n in shown[i:i + across]).rstrip() + "\n")
    out("\nFIND, SORT, TYPE, FC, EXPAND and TIMEOUT also exist on Linux and mean something else there.\nPut WIN in front for the Windows ones:  win find \"text\" file.txt\n")
    return 0


# ---------------------------------------------------------------- other command lines

def tool_cmd(shell, text):
    found = re.match(r"\s*((?:/[a-z](?::\w+)?\s+)*?)/([ck])\s*(.*)\Z", text, re.I | re.S)
    if not found:
        if text.strip() and not text.strip().startswith("/"):
            return shell.execute(text)
        if shell.batch:
            return 0
        out("This terminal takes Command Prompt commands already. Just type them.\n")
        return 0
    line = found[3].strip()
    if len(line) > 1 and line[0] == line[-1] == '"' and (line.count('"') != 2 or re.search(r"[&<>()@^|]", line) or " " not in line or not os.path.exists(real(line))):
        line = line[1:-1]
    inner = Shell(shell.commands, shell.tools)
    inner.names, inner.delayed = shell.names.copy(), "/v:on" in found[1].lower()
    here = os.getcwd()
    try:
        inner.execute(line)
        return inner.last
    except Exit as leave:
        return leave.args[0]
    finally:
        os.chdir(here)


def tool_powershell(shell, text):
    """powershell -Command ..., -File ..., with the switches of Windows PowerShell."""
    words, options = split(text), []
    at = 0
    while at < len(words):
        word = words[at][0]
        small = word.lower()
        if small.startswith(("-", "/")):
            small = "-" + small[1:]
            if "-command".startswith(small) and len(small) > 1:
                rest = [w for w, _ in words[at + 1:]]
                return shell.spawn(["pwsh", *options, "-Command", " ".join(rest)])
            if "-file".startswith(small) and len(small) > 1:
                rest = [w for w, _ in words[at + 1:]]
                return shell.spawn(["pwsh", *options, "-File", real(rest[0]) if rest else "", *rest[1:]])
            if small in ("-ep", "-ex", "-exec", "-executionpolicy", "-w", "-win", "-windowstyle", "-version", "-v"):
                at += 2
                continue
            if small == "-sta" or small == "-mta":
                at += 1
                continue
            options.append(word)
            if small in ("-encodedcommand", "-enc", "-e", "-ec", "-workingdirectory", "-wd", "-outputformat", "-inputformat") and at + 1 < len(words):
                at += 1
                options.append(words[at][0])
        elif small.endswith(".ps1"):
            return shell.spawn(["pwsh", *options, "-File", real(word), *[w for w, _ in words[at + 1:]]])
        else:
            return shell.spawn(["pwsh", *options, "-Command", " ".join(w for w, _ in words[at:])])
        at += 1
    if not options and not shell.batch:
        out("This terminal takes PowerShell commands already. Just type them.\n")
        return 0
    return shell.spawn(["pwsh", *options])


def tool_wsl(shell, text):
    text = text.strip()
    if not text:
        out("MaxOS is Linux already. Type Linux commands right here.\n")
        return 0
    text = re.sub(r"^(-e|--exec|--)\s+", "", text)
    if text.startswith("-"):
        return 1 if explain("wsl") else 1
    return shell.spawn(["bash", "-c", text])


def tool_chcp(shell, text):
    out("Active code page: 65001\n")
    return 0


def tool_choice(shell, text):
    # /T 10 and /C:YN: a value can follow after a space or a colon
    words, options = names_of(text), {}
    while words:
        word = words.pop(0)
        found = re.match(r"/(\w+|\?)(?::(.*))?\Z", word, re.S)
        if not found:
            continue
        name = found[1].upper()
        options[name] = found[2] if found[2] is not None else words.pop(0) if name in ("C", "T", "D", "M") and words else ""
    choices = options.get("C", "YN")
    if "CS" not in options:
        choices = choices.upper()
    prompt = options.get("M", "")
    if prompt and "N" not in options:
        prompt += " "
    if "N" not in options:
        prompt += "[" + ",".join(choices) + "]?"
    out(prompt)
    limit = float(options["T"]) if options.get("T", "").isdigit() else None
    until = time.time() + limit if limit is not None else None
    while True:
        if until is not None:
            import select
            if not select.select([0], [], [], max(0, until - time.time()))[0]:
                pressed = options.get("D", choices[0])
                break
        pressed = key() if os.isatty(0) else os.read(0, 1).decode("latin-1")
        if not pressed:
            return 255
        if pressed == "\x03":
            raise KeyboardInterrupt
        if "CS" not in options:
            pressed = pressed.upper()
        if pressed in choices:
            break
        if os.isatty(0):
            out("\a")
    out(pressed + "\n")
    return choices.index(pressed if "CS" in options else pressed.upper()) + 1


def tool_timeout(shell, text):
    number_ = re.search(r"-?\d+", text)
    if not number_:
        return fail("ERROR: Invalid syntax. Specify a number of seconds:  TIMEOUT /T 10")
    seconds, stays = int(number_[0]), "/nobreak" in text.lower()
    if seconds < 0:
        key("\nPress any key to continue ...")
        out("\n")
        return 0
    import select
    until = time.time() + seconds
    terminal = os.isatty(0)
    old = None
    if terminal and not stays:
        import termios
        import tty
        old = termios.tcgetattr(0)
        tty.setcbreak(0)
    try:
        out("\n")
        while True:
            left = max(0, int(until - time.time() + 0.999))
            out(f"\rWaiting for {left:3} seconds, press {'CTRL+C to quit' if stays else 'a key to continue'} ...")
            if left <= 0:
                break
            if old and select.select([0], [], [], min(1, max(0, until - time.time())))[0]:
                os.read(0, 1)
                break
            if not old:
                time.sleep(min(1, max(0, until - time.time())))
        out("\n")
    finally:
        if old:
            termios.tcsetattr(0, termios.TCSADRAIN, old)
    return 0


def tool_doskey(shell, text):
    small = text.strip().lower()
    if small in ("/history", "/h"):
        file = os.environ.get("HISTFILE") or paths.HOME + "/.bash_history"
        out("\n".join(line for line in read(file).splitlines() if not line.startswith("#")) + "\n")
        return 0
    found = re.match(r"\s*(\w[\w.-]*)=(.*)", text)
    if found:
        command = found[2].replace("$*", "").replace("$T", ";").strip()
        out(f"The same in this terminal, for as long as you want:\n  alias {found[1]}='{command}'      (put it into ~/.bashrc to keep it)\n")
        return 0
    return 0


def tool_setx(shell, text):
    names = [w for w in names_of(text) if w.lower() not in ("/m", "/u", "/s")]
    if len(names) < 2:
        return fail("ERROR: Invalid syntax. Default option is not allowed more than '2' time(s).")
    name, value = names[0], names[1]
    if not re.fullmatch(r"[A-Za-z_]\w*", name):
        return fail(f"'{name}' can't be the name of a variable on MaxOS.")
    if paths.is_windows(value) and "%" not in value:
        value = paths.to_unix(value)
    folder = (os.environ.get("XDG_CONFIG_HOME") or paths.HOME + "/.config") + "/environment.d"
    os.makedirs(folder, exist_ok=True)
    path = folder + "/50-setx.conf"
    lines = [line for line in read(path).splitlines() if line and not line.startswith(name + "=")]
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join([*lines, f'{name}="{escaped}"']) + "\n")
    out("\nSUCCESS: Specified value was saved.\n")
    return 0


def tool_mode(shell, text):
    room = shutil.get_terminal_size((80, 25))
    out(f"\nStatus for device CON:\n----------------------\n    Lines:          {room.lines}\n    Columns:        {room.columns}\n    Code page:      65001\n\n")
    return 0


def tool_subst(shell, text):
    words = names_of(text)
    if not words:
        for letter, where in paths.drives().items():
            out(f"{letter}:\\: => {where}\n")
        return 0
    return 1 if explain("subst") else 1


def tool_label(shell, text):
    return tool_explain(shell, " label")


# ---------------------------------------------------------------- the network

def adapters():
    """The network cards, with their addresses."""
    found = []
    routes = {}
    for r in data("ip", "-json", "route", "show", "default"):
        routes.setdefault(r.get("dev"), []).append(r.get("gateway", ""))
    for r in data("ip", "-json", "-6", "route", "show", "default"):
        routes.setdefault(r.get("dev"), []).append(r.get("gateway", ""))
    for link in data("ip", "-json", "addr"):
        name = link["ifname"]
        if name == "lo":
            continue
        wifi = os.path.isdir(f"/sys/class/net/{name}/wireless")
        kind = "Wireless LAN adapter" if wifi else "PPP adapter" if name.startswith(("ppp", "tun", "wg")) else "Ethernet adapter"
        item = {"name": name, "kind": kind, "mac": link.get("address", "").replace(":", "-").upper(), "up": link.get("operstate") in ("UP", "UNKNOWN") and bool(link.get("addr_info")), "gateways": routes.get(name, []),
                "v4": [a for a in link.get("addr_info", []) if a["family"] == "inet"], "v6": [a for a in link.get("addr_info", []) if a["family"] == "inet6"], "index": link.get("ifindex", 0)}
        found.append(item)
    return found


def mask(bits):
    value = (0xFFFFFFFF << (32 - bits)) & 0xFFFFFFFF
    return ".".join(str(value >> s & 255) for s in (24, 16, 8, 0))


def device_title(name):
    """The name of a network card, from the database of devices."""
    text = get("udevadm", "info", "-q", "property", f"/sys/class/net/{name}")
    model = re.search(r"(?m)^ID_MODEL_FROM_DATABASE=(.+)", text)
    vendor = re.search(r"(?m)^ID_VENDOR_FROM_DATABASE=(.+)", text)
    return " ".join(m[1] for m in (vendor, model) if m) or name


def tool_ipconfig(shell, text):
    how = text.strip().lower().lstrip("/-")
    if how.startswith("flushdns"):
        if run("resolvectl", "flush-caches", quiet=True).returncode == 0:
            out("\nMaxOS IP Configuration\n\nSuccessfully flushed the DNS Resolver Cache.\n")
        else:
            out("\nMaxOS IP Configuration\n\nMaxOS keeps no DNS cache of its own, so there is nothing to flush.\n")
        return 0
    if how.startswith(("release", "renew")):
        for card in adapters():
            if how.startswith("release"):
                run("nmcli", "device", "disconnect", card["name"], quiet=True)
            else:
                run("nmcli", "device", "connect", card["name"], quiet=True)
        if how.startswith("release"):
            return tool_ipconfig(shell, "")
        return tool_ipconfig(shell, "")
    if how.startswith("displaydns"):
        out("MaxOS keeps no DNS cache of its own. To look a name up:  nslookup NAME\n")
        return 0
    everything = how.startswith("all")
    lines = ["", "MaxOS IP Configuration", ""]

    def row(name, *values):
        # "Host Name . . . . . . . . . . . . : value", with the dots in line
        gap = 2 if name.endswith("Suffix") else 0
        dots = "".join("." if i % 2 == 0 and i >= len(name) + gap else " " for i in range(len(name), 34))
        lines.append(f"   {name}{dots}: {values[0] if values else ''}")
        lines.extend(" " * 39 + str(v) for v in values[1:])
    dns = [m for m in re.findall(r"(?m)^nameserver\s+(\S+)", read("/etc/resolv.conf"))]
    suffix = (re.findall(r"(?m)^search\s+(\S+)", read("/etc/resolv.conf")) or [""])[0]
    if everything:
        row("Host Name", os.uname().nodename)
        row("Primary Dns Suffix", "")
        row("Node Type", "Hybrid")
        row("IP Routing Enabled", "Yes" if read("/proc/sys/net/ipv4/ip_forward") == "1" else "No")
        row("WINS Proxy Enabled", "No")
        lines.append("")
    for card in adapters():
        lines += ["", f"{card['kind']} {card['name']}:", ""]
        if not card["up"]:
            row("Media State", "Media disconnected")
        row("Connection-specific DNS Suffix", suffix if card["up"] else "")
        dynamic = any(a.get("dynamic") for a in card["v4"])
        if everything:
            row("Description", device_title(card["name"]))
            row("Physical Address", card["mac"])
            row("DHCP Enabled", "Yes" if dynamic else "No")
            row("Autoconfiguration Enabled", "Yes")
        for a in card["v6"]:
            row("Link-local IPv6 Address" if a.get("scope") == "link" else "Temporary IPv6 Address" if a.get("temporary") else "IPv6 Address", a["local"] + (f"%{card['index']}" if a.get("scope") == "link" else ""))
        for a in card["v4"]:
            row("IPv4 Address", a["local"] + ("(Preferred)" if everything else ""))
            row("Subnet Mask", mask(a["prefixlen"]))
            if everything and dynamic and a.get("valid_life_time", 0) < 4294967295:
                row("Lease Expires", time.strftime("%A, %B %d, %Y %I:%M:%S %p", time.localtime(time.time() + a["valid_life_time"])))
        if card["up"]:
            row("Default Gateway", *(card["gateways"] or [""]))
            if everything:
                row("DNS Servers", *(dns or [""]))
    out("\n".join(lines) + "\n")
    return 0


def tool_getmac(shell, text):
    csv = "csv" in text.lower()
    rows = [(c["mac"], "\\Device\\" + c["name"] if c["up"] else "Media disconnected") for c in adapters()]
    if csv:
        out('"Physical Address","Transport Name"\n' + "".join(f'"{a}","{b}"\n' for a, b in rows))
    else:
        out("\nPhysical Address    Transport Name\n=================== ==========================================================\n" + "".join(f"{a:<19} {b}\n" for a, b in rows))
    return 0


def tool_ping(shell, text):
    """ping -n 4 host, -t, -l size, -w milliseconds, -4 -6. The answer looks like the one of Windows,
    because batch files search it:  ping -n 1 server | find "TTL="  """
    import subprocess
    words, options, count, size, host = names_of(text), [], 4, 32, ""
    while words:
        word = words.pop(0)
        small = word.lower().replace("/", "-", 1)
        if small == "-t":
            count = 0
        elif small in ("-n", "-l", "-w", "-i"):
            value = words.pop(0) if words else ""
            if not value.isdigit():
                return fail(f"Bad value for option {word}.")
            if small == "-n":
                count = int(value)
            elif small == "-l":
                size = int(value)
            else:
                options += ["-t", value] if small == "-i" else ["-W", str(max(int(value), 10) / 1000)]
        elif small in ("-4", "-6"):
            options.append(small)
        elif not small.startswith("-"):
            host = word
    if not host:
        return fail("IP address must be specified.")
    ping = subprocess.Popen(["ping", "-n", "-O", "-s", str(size), *options, *(["-c", str(count)] if count else []), host], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env={**os.environ, "LC_ALL": "C"})
    address, seen, times, sent, stopped = "", set(), [], 0, False

    def lost(until):
        for n in range(1, until + 1):
            if n not in seen:
                seen.add(n)
                out("Request timed out.\n")
    while True:
        try:
            line = ping.stdout.readline()
        except KeyboardInterrupt:
            stopped = True
            continue
        if not line:
            break
        if found := re.match(r"PING (\S+?) ?\(([^)]+)\)", line):
            address = found[2]
            out(f"\nPinging {host}" + (f" [{address}]" if host != address else "") + f" with {size} bytes of data:\n")
        elif found := re.match(r"\d+ bytes from (\S+?):? icmp_seq=(\d+) ttl=(\d+)(?: time=([\d.]+))?", line):
            lost(int(found[2]) - 1)
            seen.add(int(found[2]))
            took = float(found[4] or 0)
            times.append(int(took))
            out(f"Reply from {found[1]}: " + ("" if ":" in found[1] else f"bytes={size} ") + (f"time={took:.0f}ms" if took >= 1 else "time<1ms") + ("" if ":" in found[1] else f" TTL={found[3]}") + "\n")
        elif found := re.match(r"From (\S+) icmp_seq=(\d+) (.*)", line):
            seen.add(int(found[2]))
            out(f"Reply from {found[1]}: {found[3].strip().capitalize()}.\n")
        elif found := re.match(r"(\d+) packets transmitted", line):
            sent = int(found[1])
            lost(sent)
        sys.stdout.flush()
    code = ping.wait()
    if stopped and not address:
        raise KeyboardInterrupt
    if not address:
        problem = ping.stderr.read().strip()
        out(f"Ping request could not find host {host}. Please check the name and try again.\n" if re.search("not known|resol|No address", problem) else problem + "\n")
        return 1
    got = len(times)
    out(f"\nPing statistics for {address}:\n    Packets: Sent = {sent}, Received = {got}, Lost = {sent - got} ({(sent - got) * 100 // max(sent, 1)}% loss),\n")
    if times:
        out(f"Approximate round trip times in milli-seconds:\n    Minimum = {min(times)}ms, Maximum = {max(times)}ms, Average = {sum(times) // got}ms\n")
    if stopped:
        raise KeyboardInterrupt
    return 0 if times else code or 1


def tool_tracert(shell, text):
    words, options, host = names_of(text), [], ""
    while words:
        word = words.pop(0)
        if word.lower() in ("-h", "/h") and words:
            options += ["-m", words.pop(0)]
        elif word.lower() in ("-d", "/d"):
            options.append("-n")
        elif word.lower() in ("-w", "/w") and words:
            words.pop(0)
        elif not word.startswith(("-", "/")):
            host = word
    if not host:
        return fail("Usage: tracert [-d] [-h maximum_hops] target_name")
    if shutil.which("traceroute"):
        return shell.spawn(["traceroute", *options, host])
    return shell.spawn(["tracepath", *options, host])


def tool_netstat(shell, text):
    small = text.lower().replace("/", "-")
    letters = "".join(re.findall(r"-(\w+)", small))
    if "r" in letters:
        return tool_route(shell, " print")
    if "e" in letters or "s" in letters:
        sums = [0] * 8
        for line in read("/proc/net/dev").splitlines()[2:]:
            name, _, numbers = line.partition(":")
            n = [int(x) for x in numbers.split()]
            if name.strip() != "lo":
                sums = [a + b for a, b in zip(sums, (n[0], n[8], n[1] - n[7], n[9], n[7], 0, n[3] + n[11], n[2] + n[10]))]
        out(f"Interface Statistics\n\n                           Received            Sent\n\nBytes                    {sums[0]:>10}      {sums[1]:>10}\nUnicast packets          {sums[2]:>10}      {sums[3]:>10}\n"
            f"Non-unicast packets      {sums[4]:>10}      {sums[5]:>10}\nDiscards                 {sums[6]:>10}\nErrors                   {sums[7]:>10}\n")
        return 0
    command = ["ss", "-tun", "-p"] + (["-a"] if "a" in letters else [])
    if "n" not in letters:
        command[1] = "-tu"
    rows = get(*command, "-H")
    show_pid, program = "o" in letters, "b" in letters
    out("\nActive Connections\n\n  Proto  Local Address          Foreign Address        State" + ("           PID" if show_pid else "") + "\n")
    states = {"LISTEN": "LISTENING", "ESTAB": "ESTABLISHED", "UNCONN": "", "TIME-WAIT": "TIME_WAIT", "CLOSE-WAIT": "CLOSE_WAIT", "SYN-SENT": "SYN_SENT", "FIN-WAIT-1": "FIN_WAIT_1", "FIN-WAIT-2": "FIN_WAIT_2", "LAST-ACK": "LAST_ACK"}
    for line in rows.splitlines():
        parts = line.split()
        if len(parts) < 6:
            continue
        kind, state, local, foreign = parts[0], parts[1], parts[4], parts[5]
        pid = re.search(r'\("([^"]*)",pid=(\d+)', line)
        local, foreign = (re.sub(r"%\w+", "", a).replace("*:", "0.0.0.0:") for a in (local, foreign))
        if kind == "udp":
            foreign = "*:*"
        out(f"  {kind.upper():<6} {local:<22} {foreign:<22} {states.get(state, state):<15}" + (f" {pid[2] if pid else '-'}" if show_pid else "") + "\n")
        if program and pid:
            out(f" [{pid[1]}]\n")
    return 0


def tool_arp(shell, text):
    links = {link["ifname"]: link for link in data("ip", "-json", "addr")}
    table_ = {}
    for n in data("ip", "-json", "neigh"):
        if ":" not in n.get("dst", "") and n.get("lladdr"):
            table_.setdefault(n["dev"], []).append(n)
    if not table_:
        out("No ARP Entries Found.\n")
        return 0
    for dev, rows in table_.items():
        own = next((a["local"] for a in links.get(dev, {}).get("addr_info", []) if a["family"] == "inet"), dev)
        out(f"\nInterface: {own} --- 0x{links.get(dev, {}).get('ifindex', 0):x}\n  Internet Address      Physical Address      Type\n")
        for n in rows:
            out(f"  {n['dst']:<21} {n['lladdr'].replace(':', '-'):<21} {'static' if 'PERMANENT' in n.get('state', []) else 'dynamic'}\n")
    return 0


def tool_route(shell, text):
    words = names_of(text)
    if words and words[0].lower() not in ("print",):
        return 1 if explain("route") else 1
    line = "=" * 75
    out(line + "\nInterface List\n")
    cards = adapters()
    for card in cards:
        out(f"{card['index']:3}...{card['mac'].replace('-', ' ').lower()} ......{device_title(card['name'])}\n")
    out(f"  1...........................Software Loopback Interface 1\n{line}\n\nIPv4 Route Table\n{line}\nActive Routes:\nNetwork Destination        Netmask          Gateway       Interface  Metric\n")
    own = {c["name"]: (c["v4"] or [{"local": ""}])[0]["local"] for c in cards}
    for r in data("ip", "-json", "-4", "route"):
        to, _, bits = r["dst"].partition("/")
        to, bits = ("0.0.0.0", 0) if to == "default" else (to, int(bits or 32))
        out(f"{to:>17} {mask(bits) if bits else '0.0.0.0':>16} {r.get('gateway', 'On-link'):>16} {own.get(r.get('dev'), ''):>15} {r.get('metric', 0):>6}\n")
    out(line + "\n")
    return 0


def tool_nslookup(shell, text):
    if shutil.which("nslookup"):
        return shell.spawn(["nslookup", *names_of(text)])
    import socket
    names = [w for w in names_of(text) if not w.startswith("-")]
    if not names:
        return fail("Type a name to look up:  nslookup example.com")
    server = (re.findall(r"(?m)^nameserver\s+(\S+)", read("/etc/resolv.conf")) or ["?"])[0]
    out(f"Server:  UnKnown\nAddress:  {server}\n\n")
    try:
        if re.fullmatch(r"[\d.]+|[0-9a-f:]+", names[0]):
            out(f"Name:    {socket.gethostbyaddr(names[0])[0]}\nAddress:  {names[0]}\n\n")
            return 0
        found = list(dict.fromkeys(a[4][0] for a in socket.getaddrinfo(names[0], None)))
    except OSError:
        return fail(f"*** UnKnown can't find {names[0]}: Non-existent domain")
    out(f"Non-authoritative answer:\nName:    {names[0]}\nAddress{'es' if len(found) > 1 else ''}:  " + "\n          ".join(found) + "\n\n")
    return 0


def tool_netsh(shell, text):
    small = " ".join(names_of(text)).lower()
    if re.match(r"(wlan|wl\w*) sh\w* pr\w*", small):
        name = re.search(r'name=("[^"]*"|\S+)', text, re.I)
        if name:
            wanted = name[1].strip('"')
            keys = get("nmcli", "--show-secrets", "-g", "802-11-wireless.ssid,802-11-wireless-security.key-mgmt,802-11-wireless-security.psk", "connection", "show", wanted).split("\n")
            if len(keys) < 3:
                return fail(f'Profile "{wanted}" is not found on the system.')
            out(f"\nProfile {wanted}:\n    SSID name              : \"{keys[0]}\"\n    Authentication         : {keys[1]}\n" + (f"    Key Content            : {keys[2]}\n" if "key=clear" in small else ""))
            return 0
        rows = [line.split(":")[0] for line in get("nmcli", "-t", "-f", "NAME,TYPE", "connection", "show").splitlines() if "wireless" in line]
        out("\nUser profiles\n-------------\n" + "".join(f"    All User Profile     : {n}\n" for n in rows) + "\n")
        return 0
    if re.match(r"wlan sh\w* net\w*", small):
        return shell.spawn(["nmcli", "device", "wifi", "list"])
    if re.match(r"wlan sh\w* int\w*", small):
        return shell.spawn(["nmcli", "-f", "GENERAL,IP4,WIFI-PROPERTIES", "device", "show"])
    found = re.match(r"wlan connect .*?name=(\"[^\"]*\"|\S+)", text.strip(), re.I)
    if found:
        return shell.spawn(["nmcli", "connection", "up", found[1].strip('"')])
    if small.startswith("wlan disconnect"):
        return shell.spawn(["nmcli", "radio", "wifi", "off"])
    if re.match(r"int\w* (ip|ipv4|ipv6) sh\w* (conf|addr|dns)", small):
        return tool_ipconfig(shell, " /all")
    if re.match(r"int\w* sh\w* int", small):
        out("\nAdmin State    State          Type             Interface Name\n-------------------------------------------------------------------------\n")
        for c in adapters():
            out(f"{'Enabled':<14} {'Connected' if c['up'] else 'Disconnected':<14} {'Dedicated':<16} {c['name']}\n")
        return 0
    if re.match(r"advfirewall sh\w*|firewall sh\w*", small):
        return shell.spawn(["maxos-firewall", "status"])
    found = re.match(r"advfirewall set \w+ state (on|off)|firewall set opmode (?:mode=)?(enable|disable)", small)
    if found:
        return shell.spawn(["maxos-firewall", "on" if (found[1] or found[2]) in ("on", "enable") else "off"])
    if re.match(r"(winsock|int\w* ip\w*|int\w* tcp) reset", small):
        out("Nothing to reset: MaxOS keeps no Winsock catalog. To start the network again:\n  sudo systemctl restart NetworkManager\n")
        return 0
    return 1 if explain("netsh") else 1


# ---------------------------------------------------------------- programs that run

def processes():
    """Every running program: name, number, owner, memory in KB, processor seconds."""
    page, ticks = os.sysconf("SC_PAGE_SIZE") // 1024, os.sysconf("SC_CLK_TCK")
    for number in sorted((int(n) for n in os.listdir("/proc") if n.isdigit())):
        try:
            with open(f"/proc/{number}/stat", encoding="utf-8", errors="replace") as f:
                text = f.read()
            info = os.stat(f"/proc/{number}")
        except OSError:
            continue
        name, rest = text[text.index("(") + 1:text.rindex(")")], text[text.rindex(")") + 2:].split()
        if rest[1] == "2" or number == 2:  # parts of the kernel
            continue
        command = read(f"/proc/{number}/cmdline").split("\0")
        base = os.path.basename(command[0].replace("\\", "/")) if command and command[0] else ""
        if len(name) == 15 and base.startswith(name):
            name = base  # the kernel cuts names off
        elif base.lower().endswith(".exe"):
            name = base
        yield {"name": name, "pid": number, "uid": info.st_uid, "memory": int(rest[21]) * page, "seconds": (int(rest[11]) + int(rest[12])) // ticks, "command": " ".join(command), "parent": int(rest[1]), "state": rest[0]}


def user_name(uid):
    import pwd
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def filtered(items, conditions):
    for text in conditions:
        found = re.match(r"\s*(\w+)\s+(eq|ne|gt|lt|ge|le)\s+(.*)", text, re.I)
        if not found:
            raise ValueError(text)
        field, how, value = found[1].upper(), found[2].lower(), found[3].strip()

        def fits(p):
            have = {"IMAGENAME": p["name"], "PID": p["pid"], "MEMUSAGE": p["memory"], "USERNAME": user_name(p["uid"]), "STATUS": "RUNNING", "SESSIONNAME": "Console", "SESSION": 1, "SERVICES": "", "WINDOWTITLE": p["command"], "CPUTIME": p["seconds"], "MODULES": ""}.get(field, "")
            if isinstance(have, int):
                want = int(re.sub(r"\D", "", value) or 0)
                return {"eq": have == want, "ne": have != want, "gt": have > want, "lt": have < want, "ge": have >= want, "le": have <= want}[how]
            same = bool(wild(value).match(have)) or bool(wild(re.sub(r"\.exe\Z", "", value, flags=re.I)).match(have))
            return same if how == "eq" else not same
        items = [p for p in items if fits(p)]
    return items


def options_of(text, with_value):
    """Switches of tools like TASKLIST, whose values follow after a space."""
    words, found, names = names_of(text), {}, []
    while words:
        word = words.pop(0)
        if word[:1] in "/-" and len(word) > 1:
            name, sign, value = word[1:].partition(":")
            name = name.lower()
            found.setdefault(name, []).append(value if sign else words.pop(0) if name in with_value and words else "")
        else:
            names.append(word)
    return found, names


def tool_tasklist(shell, text):
    found, _ = options_of(text, ("fi", "fo", "s", "u", "p"))
    try:
        items = filtered(list(processes()), found.get("fi", []))
    except ValueError:
        return fail("ERROR: The search filter cannot be recognized.")
    if not items:
        out("INFO: No tasks are running which match the specified criteria.\n")
        return 0
    how, long_, services = found.get("fo", ["table"])[0].lower(), "v" in found, "svc" in found
    heads = ["Image Name", "PID"] + (["Services"] if services else ["Session Name", "Session#", "Mem Usage"]) + (["Status", "User Name", "CPU Time", "Window Title"] if long_ and not services else [])
    rows = []
    for p in items:
        mine = p["uid"] >= 1000 or p["uid"] == os.getuid()
        row = [p["name"], str(p["pid"])]
        if services:
            unit = re.search(r"([^/]+)\.service", read(f"/proc/{p['pid']}/cgroup").replace("user@", ""))
            row.append(unit[1] if unit else "N/A")
        else:
            row += ["Console" if mine else "Services", "1" if mine else "0", f"{commas(p['memory'])} K"]
        if long_ and not services:
            row += ["Running", user_name(p["uid"]), f"{p['seconds'] // 3600}:{p['seconds'] // 60 % 60:02d}:{p['seconds'] % 60:02d}", "N/A"]
        rows.append(row)
    if how == "csv":
        out(("" if "nh" in found else ",".join(f'"{h}"' for h in heads) + "\n") + "".join(",".join(f'"{v}"' for v in row) + "\n" for row in rows))
    elif how == "list":
        out("".join("\n" + "".join(f"{h + ':':<13} {v}\n" for h, v in zip(heads, row)) for row in rows))
    else:
        widths = [25, 8] + ([44] if services else [16, 11, 12]) + ([15, 24, 12, 24] if long_ and not services else [])
        right = {"PID", "Session#", "Mem Usage", "CPU Time"}
        if "nh" not in found:
            out("\n" + " ".join(h.rjust(w) if h in right else h.ljust(w) for h, w in zip(heads, widths)) + "\n" + " ".join("=" * w for w in widths) + "\n")
        out("".join(" ".join(v[:w].rjust(w) if h in right else v[:w].ljust(w) for h, v, w in zip(heads, row, widths)) + "\n" for row in rows))
    return 0


def tool_taskkill(shell, text):
    found, _ = options_of(text, ("im", "pid", "fi", "s", "u", "p"))
    force, tree = "f" in found, "t" in found
    items = list(processes())
    wanted, code = [], 0
    try:
        if found.get("fi"):
            wanted = filtered(items, found["fi"])
            if found.get("im") and found["im"][0] != "*":
                wanted = [p for p in wanted if wild(found["im"][0]).match(p["name"])]
        else:
            for name in found.get("im", []):
                fits = [wild(name).match, wild(re.sub(r"\.exe\Z", "", name, flags=re.I)).match]
                some = [p for p in items if any(f(p["name"]) for f in fits)]
                if not some:
                    code = fail(f'ERROR: The process "{name}" not found.', 128)
                wanted += some
    except ValueError:
        return fail("ERROR: The search filter cannot be recognized.")
    for number in found.get("pid", []):
        some = [p for p in items if str(p["pid"]) == number]
        if not some:
            code = fail(f'ERROR: The process "{number}" not found.', 128)
        wanted += some
    if not found.get("im") and not found.get("pid") and not found.get("fi"):
        return fail('ERROR: Invalid syntax. Neither /FI nor /PID nor /IM were specified.\nType "TASKKILL /?" for usage.')
    if tree:
        more, seen = list(wanted), {p["pid"] for p in wanted}
        while more:
            parent = more.pop()["pid"]
            for p in items:
                if p["parent"] == parent and p["pid"] not in seen:
                    seen.add(p["pid"])
                    wanted.append(p)
                    more.append(p)
    for p in wanted:
        if p["pid"] in (os.getpid(), 1):
            continue
        named = f'"{p["name"]}" with PID {p["pid"]}' if not found.get("pid") else f"with PID {p['pid']}"
        try:
            os.kill(p["pid"], signal.SIGKILL if force else signal.SIGTERM)
            out(f"SUCCESS: The process {named} has been terminated.\n" if force else f"SUCCESS: Sent termination signal to the process {named}.\n")
        except PermissionError:
            code = fail(f"ERROR: The process {named} could not be terminated.\nReason: {DENIED}  It belongs to {user_name(p['uid'])}; try  sudo kill {p['pid']}")
        except ProcessLookupError:
            pass
    return code


def tool_tskill(shell, text):
    words = names_of(text)
    return tool_taskkill(shell, " /f " + (f"/pid {words[0]}" if words and words[0].isdigit() else f"/im {words[0]}*" if words else ""))


def tool_query(shell, text):
    kind = (names_of(text) or ["user"])[0].lower()
    if kind.startswith("process"):
        return tool_tasklist(shell, "")
    out(" USERNAME              SESSIONNAME        ID  STATE   IDLE TIME  LOGON TIME\n")
    for line in get("loginctl", "list-sessions", "--no-legend").splitlines():
        parts = line.split()
        if len(parts) >= 3 and int(parts[1]) >= 1000:
            since = get("loginctl", "show-session", parts[0], "-p", "Timestamp", "--value").strip()
            mark = ">" if parts[2] == paths.USER else " "
            out(f"{mark}{parts[2]:<22}{'console':<18}{parts[0]:>3}  Active      none   {' '.join(since.split()[1:3])}\n")
    return 0


# ---------------------------------------------------------------- services

SERVICES = {  # names on Windows and what does this on MaxOS
    "spooler": "cups", "audiosrv": "user:pipewire", "bits": "", "wuauserv": "maxos-update", "dhcp": "NetworkManager", "dnscache": "systemd-resolved", "wlansvc": "NetworkManager", "lanmanserver": "smbd",
    "sshd": "ssh", "termservice": "", "w32time": "systemd-timesyncd", "mpssvc": "maxos-firewall", "bthserv": "bluetooth", "schedule": "cron", "eventlog": "systemd-journald"}


def service(name):
    """The unit behind the name of a service."""
    known = SERVICES.get(name.lower())
    unit = known if known else name
    if unit.startswith("user:"):
        return ["systemctl", "--user"], unit[5:]
    return ["systemctl"], unit


def service_facts(command, unit):
    text = get(*command, "show", unit, "-p", "Id,Description,LoadState,ActiveState,SubState,UnitFileState,MainPID,ExecStart")
    return dict(line.split("=", 1) for line in text.splitlines() if "=" in line)


STATES = {"active": ("4", "RUNNING"), "inactive": ("1", "STOPPED"), "failed": ("1", "STOPPED"), "activating": ("2", "START_PENDING"), "deactivating": ("3", "STOP_PENDING")}


def show_service(name, facts, long_=False):
    number, word = STATES.get(facts.get("ActiveState"), ("1", "STOPPED"))
    out(f"\nSERVICE_NAME: {name}\n" + (f"DISPLAY_NAME: {facts.get('Description', '')}\n" if long_ is None or long_ else "") +
        f"        TYPE               : 10  WIN32_OWN_PROCESS\n        STATE              : {number}  {word}\n        WIN32_EXIT_CODE    : 0  (0x0)\n" + (f"        PID                : {facts.get('MainPID', 0)}\n" if long_ else ""))


def change_service(name, how):
    """Starting and stopping asks for permission by itself."""
    command, unit = service(name)
    facts = service_facts(command, unit)
    if facts.get("LoadState") != "loaded":
        return None, facts
    return run(*command, how, unit), facts


def tool_sc(shell, text):
    words = names_of(text)
    how = words[0].lower() if words else ""
    if how in ("query", "queryex", "qc", "qdescription"):
        if len(words) > 1 and "=" not in words[1]:
            command, unit = service(words[1])
            facts = service_facts(command, unit)
            if facts.get("LoadState") != "loaded":
                return fail("[SC] EnumQueryServicesStatus:OpenService FAILED 1060:\n\nThe specified service does not exist as an installed service.\n", 36)
            if how == "qc":
                start = {"enabled": "2   AUTO_START", "disabled": "4   DISABLED"}.get(facts.get("UnitFileState"), "3   DEMAND_START")
                path = re.search(r"path=(\S+)", facts.get("ExecStart", ""))
                out(f"[SC] QueryServiceConfig SUCCESS\n\nSERVICE_NAME: {words[1]}\n        START_TYPE         : {start}\n        BINARY_PATH_NAME   : {path[1] if path else ''}\n        DISPLAY_NAME       : {facts.get('Description', '')}\n")
            else:
                show_service(words[1], facts, how == "queryex")
            return 0
        every = "all" in text.lower() or "inactive" in text.lower()
        for line in get("systemctl", "list-units", "--type=service", "--no-legend", "--plain", *(["--all"] if every else ["--state=running"])).splitlines():
            unit, _, active, _, *about = line.split(None, 4)
            show_service(unit.removesuffix(".service"), {"ActiveState": active, "Description": "".join(about)}, None)
        return 0
    if how in ("start", "stop") and len(words) > 1:
        done, facts = change_service(words[1], how)
        if done is None:
            return fail(f"[SC] {how.capitalize()}Service FAILED 1060:\n\nThe specified service does not exist as an installed service.\n", 36)
        if done.returncode:
            return fail(f"[SC] {how.capitalize()}Service FAILED:\n\n{done.stderr.strip()}\n", 5)
        show_service(words[1], service_facts(*service(words[1])))
        return 0
    if how == "config" and len(words) > 2:
        found = re.search(r"start=\s*(auto|demand|disabled|delayed-auto)", text, re.I)
        if found:
            command, unit = service(words[1])
            change = {"auto": "enable", "delayed-auto": "enable", "demand": "disable", "disabled": "mask"}[found[1].lower()]
            done = run(*command, change, unit)
            if done.returncode:
                return fail(done.stderr.strip())
            out("[SC] ChangeServiceConfig SUCCESS\n")
            return 0
    return 1 if explain("sc") else fail("sc query [NAME], sc start NAME, sc stop NAME, sc config NAME start= auto|demand|disabled")


# ---------------------------------------------------------------- net

def tool_net(shell, text):
    words = names_of(text)
    how, rest = (words[0].lower(), words[1:]) if words else ("", [])
    done = "The command completed successfully.\n\n"
    if how in ("user", "users"):
        import grp
        import pwd
        people = [p for p in pwd.getpwall() if 1000 <= p.pw_uid < 60000]
        if not rest:
            out(f"\nUser accounts for \\\\{os.uname().nodename.upper()}\n\n{'-' * 79}\n")
            for i in range(0, len(people), 3):
                out("".join(p.pw_name.ljust(25) for p in people[i:i + 3]).rstrip() + "\n")
            out(done)
            return 0
        if any(w.startswith("/") for w in rest) or len(rest) > 1:
            return 1 if explain("net user") else 1
        one = next((p for p in people if p.pw_name.lower() == rest[0].lower()), None)
        if not one:
            return fail("The user name could not be found.\n\nMore help is available by typing NET HELPMSG 2221.\n", 2)
        groups = [g.gr_name for g in grp.getgrall() if one.pw_name in g.gr_mem]
        admin = "sudo" in groups
        out(f"{'User name':<29}{one.pw_name}\n{'Full Name':<29}{one.pw_gecos.split(',')[0]}\n{'Account active':<29}Yes\n{'Home directory':<29}{paths.to_windows(one.pw_dir)}\n\n{'Local Group Memberships':<29}{'*Administrators' if admin else '*Users'}\n{'Global Group memberships':<29}{' '.join('*' + g for g in groups) or '*None'}\n" + done)
        return 0
    if how == "localgroup":
        import grp
        if not rest:
            out(f"\nAliases for \\\\{os.uname().nodename.upper()}\n\n{'-' * 79}\n*Administrators\n" + "".join(f"*{g.gr_name}\n" for g in grp.getgrall() if g.gr_mem) + done)
            return 0
        name = {"administrators": "sudo", "users": "users"}.get(rest[0].lower(), rest[0])
        try:
            group = grp.getgrnam(name)
        except KeyError:
            return fail("The specified local group does not exist.", 2)
        if len(rest) > 1:
            return 1 if explain("net user") else 1
        out(f"Alias name     {rest[0]}\nComment\n\nMembers\n\n{'-' * 79}\n" + "".join(m + "\n" for m in group.gr_mem) + done)
        return 0
    if how in ("start", "stop"):
        if not rest and how == "start":
            out("These services are started:\n\n")
            for line in get("systemctl", "list-units", "--type=service", "--state=running", "--no-legend", "--plain").splitlines():
                out("   " + (line.split(None, 4) + [""])[4] + "\n")
            out("\n" + done)
            return 0
        if rest:
            result, facts = change_service(rest[0], how)
            if result is None:
                return fail("The service name is invalid.\n\nMore help is available by typing NET HELPMSG 2185.\n", 2)
            about = facts.get("Description", rest[0])
            if result.returncode:
                return fail(f"The {about} service could not be {'started' if how == 'start' else 'stopped'}.\n{result.stderr.strip()}\n", 2)
            out(f"The {about} service is {'starting' if how == 'start' else 'stopping'}.\nThe {about} service was {'started' if how == 'start' else 'stopped'} successfully.\n\n")
            return 0
    if how == "use":
        return net_use(shell, rest, text, done)
    if how == "share":
        return net_share(shell, rest, done)
    if how == "view":
        if rest:
            return shell.spawn(["gio", "list", "smb://" + rest[0].strip("\\") + "/"])
        out("Server Name            Remark\n\n" + "-" * 79 + "\n")
        for line in get("timeout", "4", "avahi-browse", "-trp", "_smb._tcp").splitlines():
            parts = line.split(";")
            if len(parts) > 7 and parts[0] == "=":
                out(f"\\\\{parts[6].removesuffix('.local').upper():<20} {parts[7]}\n")
        out(done)
        return 0
    if how == "time":
        out(f"Current time at \\\\{os.uname().nodename.upper()} is {time.strftime('%m/%d/%Y %I:%M:%S %p')}\n\n" + done)
        return 0
    if how in ("config", "statistics", "stats"):
        up = float(read("/proc/uptime", "0").split()[0])
        out(f"{'Computer name':<37}\\\\{os.uname().nodename.upper()}\n{'User name':<37}{paths.USER}\n{'Statistics since':<37}{time.strftime('%m/%d/%Y %I:%M:%S %p', time.localtime(time.time() - up))}\n{'Software version':<37}MaxOS\n" + done)
        return 0
    if how == "accounts":
        out(f"{'Minimum password length:':<53}0\n{'Computer role:':<53}WORKSTATION\n" + done)
        return 0
    if how == "helpmsg":
        number = int(rest[0]) if rest and rest[0].isdigit() else -1
        if number not in MESSAGES:
            return fail(f"{number if number >= 0 else 'That'} is not a Windows message that MaxOS knows.", 2)
        out(f"\n{MESSAGES[number]}\n\n")
        return 0
    if how and explain("net " + how):
        return 1
    return fail("The syntax of this command is:\n\nNET\n    [ ACCOUNTS | CONFIG | LOCALGROUP | SHARE | START | STATISTICS | STOP |\n      TIME | USE | USER | VIEW ]")


def net_share(shell, rest, done):
    """Lists, adds and removes shared folders:  net share NAME=FOLDER [/grant:WHO,change]   net share NAME /delete"""
    if not rest:
        found = json.loads(get("maxos-sharing", "--json") or "{}").get("shares", [])
        out("\nShare name   Resource                        Remark\n\n" + "-" * 79 + "\n")
        for share in found:
            out(f"{share['name']:<12} {paths.to_windows(share['path']):<31} {'' if share['write'] else 'Read only'}\n")
        out(done)
        return 0
    switches = [w.lower() for w in rest if re.match(r"/[a-z]", w, re.I) and "=" not in w]
    words = [w for w in rest if w.lower() not in switches]
    name, _, folder = " ".join(words).partition("=")
    if folder and all(s.startswith(("/grant:", "/remark:", "/users:", "/unlimited", "/cache:")) for s in switches):
        change = any(re.search(r",(change|full)$", s) for s in switches)
        return shell.spawn(["maxos-sharing", "add", paths.to_unix(folder), name.strip(), *(["--write"] if change else [])]) or out(f"{name.strip()} was shared successfully.\n\n") or 0
    if name and switches == ["/delete"]:
        return shell.spawn(["maxos-sharing", "remove", name.strip()]) or out(f"{name.strip()} was deleted successfully.\n\n") or 0
    explain("net share")
    return 1


def net_use(shell, rest, text, done):
    if not rest:
        out("New connections will be remembered.\n\n\nStatus       Local     Remote                    Network\n\n" + "-" * 79 + "\n")
        base = f"/run/user/{os.getuid()}/gvfs"
        for name in sorted(os.listdir(base)) if os.path.isdir(base) else []:
            found = re.match(r"smb-share:.*?server=([^,]+).*?share=([^,]+)", name)
            if found:
                out(f"{'OK':<12} {'':<9} \\\\{found[1]}\\{found[2]:<20} MaxOS\n")
        out(done)
        return 0
    words = [w for w in rest if not w.startswith("/")]
    share = next((w for w in words if w.startswith("\\\\")), "")
    if "/delete" in text.lower() or "/d" in [w.lower() for w in rest]:
        target = share or (paths.drives().get(words[0][:1].upper()) if words else "")
        if not target:
            return fail("The network connection could not be found.", 2)
        address = "smb://" + target.strip("\\").replace("\\", "/") if share else target
        result = run("gio", "mount", "-u", address)
        if result.returncode:
            return fail(result.stderr.strip(), 2)
        out(f"{share or words[0]} was deleted successfully.\n\n")
        return 0
    if not share:
        return fail("The syntax of this command is:\n\nNET USE \\\\server\\share", 2)
    address = "smb://" + share.strip("\\").replace("\\", "/")
    code = shell.spawn(["gio", "mount", address])
    if code == 0:
        out(done)
        out(f"It is in Files under Network, and here:\n  cd {share}\n")
    return code


# ---------------------------------------------------------------- facts about the computer

def dmi(name):
    text = read(f"/sys/class/dmi/id/{name}")
    return "" if text.lower() in ("to be filled by o.e.m.", "default string", "system product name", "system manufacturer", "none") else text


def cpu_name():
    found = re.search(r"(?m)^model name\s*:\s*(.*)", read("/proc/cpuinfo"))
    return found[1] if found else "x86-64"


def memory():
    return {k: int(v) for k, v in re.findall(r"(?m)^(\w+):\s+(\d+) kB", read("/proc/meminfo"))}


def release():
    found = dict(re.findall(r'(?m)^(\w+)="?([^"\n]*)', read("/etc/os-release")))
    return found.get("PRETTY_NAME", "MaxOS"), found.get("VERSION_ID", "")


def tool_systeminfo(shell, text):
    m = memory()
    up = float(read("/proc/uptime", "0").split()[0])
    name, version = release()
    installed = ""
    for path in ("/etc/machine-id", "/etc/maxos", "/etc/hostname"):
        if os.path.exists(path):
            installed = time.strftime("%m/%d/%Y, %I:%M:%S %p", time.localtime(os.stat(path).st_mtime))
            break
    rows = [("Host Name", os.uname().nodename.upper()), ("OS Name", name), ("OS Version", f"{version} (Linux {os.uname().release})"), ("OS Manufacturer", "MaxOS"), ("OS Configuration", "Standalone Workstation"),
            ("Registered Owner", paths.USER), ("Original Install Date", installed), ("System Boot Time", time.strftime("%m/%d/%Y, %I:%M:%S %p", time.localtime(time.time() - up))),
            ("System Manufacturer", dmi("sys_vendor")), ("System Model", dmi("product_name")), ("System Type", "x64-based PC"), ("Processor(s)", f"1 Processor(s) Installed.\n{'':27}[01]: {cpu_name()}"),
            ("BIOS Version", f"{dmi('bios_vendor')} {dmi('bios_version')}, {dmi('bios_date')}"), ("Windows Directory", "C:\\Windows"), ("System Locale", os.environ.get("LANG", "").split(".")[0].lower().replace("_", "-")),
            ("Time Zone", time.strftime("(UTC%z) ") + (os.readlink("/etc/localtime").split("zoneinfo/")[-1] if os.path.islink("/etc/localtime") else "")),
            ("Total Physical Memory", f"{commas(m['MemTotal'] // 1024)} MB"), ("Available Physical Memory", f"{commas(m['MemAvailable'] // 1024)} MB"),
            ("Virtual Memory: Max Size", f"{commas((m['MemTotal'] + m.get('SwapTotal', 0)) // 1024)} MB"), ("Virtual Memory: Available", f"{commas((m['MemAvailable'] + m.get('SwapFree', 0)) // 1024)} MB"),
            ("Domain", "WORKGROUP"), ("Logon Server", "\\\\" + os.uname().nodename.upper())]
    cards = adapters()
    rows.append(("Network Card(s)", f"{len(cards)} NIC(s) Installed." + "".join(f"\n{'':27}[{i:02d}]: {device_title(c['name'])}" + "".join(f"\n{'':33}[{j:02d}]: {a['local']}" for j, a in enumerate(c["v4"] + c["v6"], 1)) for i, c in enumerate(cards, 1))))
    virtual = get("systemd-detect-virt").strip()
    rows.append(("Hyper-V Requirements", "A hypervisor has been detected." if virtual not in ("", "none") else "VM Monitor Mode Extensions: " + ("Yes" if re.search(r"\b(vmx|svm)\b", read("/proc/cpuinfo")) else "No")))
    out("\n" + "".join(f"{k + ':':<27}{v}\n" for k, v in rows))
    return 0


def tool_hostname(shell, text):
    out(os.uname().nodename + "\n")
    return 0


def tool_whoami(shell, text):
    small = text.lower()
    host = os.uname().nodename.lower()
    user = f"{host}\\{user_name(os.getuid())}"
    if not small.strip():
        out(user + "\n")
        return 0
    if "/user" in small or "/all" in small:
        out(f"\nUSER INFORMATION\n----------------\n\nUser Name{' ' * max(1, len(user) - 8)}UID\n{'=' * len(user)} ====\n{user} {os.getuid()}\n")
    if "/groups" in small or "/all" in small:
        import grp
        out("\nGROUP INFORMATION\n-----------------\n\nGroup Name           GID\n==================== =====\n")
        for g in sorted(set(os.getgroups())):
            try:
                name = grp.getgrgid(g).gr_name
            except KeyError:
                name = str(g)
            out(f"{name:<20} {g}\n")
    if "/priv" in small or "/all" in small:
        admin = "sudo" in get("id", "-Gn").split()
        out(f"\nPRIVILEGES INFORMATION\n----------------------\n\n{'Administrator: with  sudo COMMAND' if admin or os.getuid() == 0 else 'Standard account: an administrator has to allow changes to the system'}\n")
    return 0


def tool_driverquery(shell, text):
    out("\nModule Name  Display Name           Driver Type   Size (KB)\n============ ====================== ============= =========\n")
    for line in sorted(read("/proc/modules").splitlines()):
        name, size, *_ = line.split()
        out(f"{name[:12]:<12} {name[:22]:<22} {'Kernel':<13} {int(size) // 1024:>9}\n")
    return 0


def tool_powercfg(shell, text):
    small = text.lower()
    if re.search(r"[/-](l|list|getactivescheme|s|setactive)\b", small):
        found = get("busctl", "get-property", "net.hadess.PowerProfiles", "/net/hadess/PowerProfiles", "net.hadess.PowerProfiles", "ActiveProfile")
        active = (re.search(r'"([^"]*)"', found) or [0, "balanced"])[1]
        wanted = re.search(r"[/-](?:s|setactive)\s+(\S+)", small)
        if wanted:
            to = {"scheme_min": "performance", "scheme_max": "power-saver", "scheme_balanced": "balanced"}.get(wanted[1], wanted[1])
            done = run("powerprofilesctl", "set", to)
            return fail(done.stderr.strip() or "This computer has no such power plan.") if done.returncode else 0
        out("\nExisting Power Schemes (* Active)\n-----------------------------------\n" + "".join(f"Power Scheme: ({n}){' *' if n == active else ''}\n" for n in ("power-saver", "balanced", "performance")))
        return 0
    if "batteryreport" in small or "battery" in small:
        shown = False
        for name in sorted(os.listdir("/sys/class/power_supply")) if os.path.isdir("/sys/class/power_supply") else []:
            base = f"/sys/class/power_supply/{name}/"
            if read(base + "type") != "Battery" or read(base + "scope") == "Device":
                continue
            shown = True
            design, full = (int(read(base + f"energy_{k}") or read(base + f"charge_{k}") or 0) for k in ("full_design", "full"))
            out(f"\nBattery {name}\n  Name               {read(base + 'model_name')}\n  Manufacturer       {read(base + 'manufacturer')}\n  Charge             {read(base + 'capacity')} % ({read(base + 'status')})\n  Health             {full * 100 // design if design else '?'} % of the capacity when new\n  Cycles             {read(base + 'cycle_count') or '?'}\n")
        return 0 if shown else fail("This computer has no battery.")
    if "requests" in small:
        return shell.spawn(["systemd-inhibit", "--list"])
    if "lastwake" in small:
        return shell.spawn(["journalctl", "-b", "-t", "systemd-sleep", "--no-pager", "-n", "4"])
    return 1 if explain("powercfg") else 1


def tool_shutdown(shell, text):
    small = text.lower().replace("-", "/")
    delay = re.search(r"/t\s*:?\s*(\d+)", small)
    seconds = int(delay[1]) if delay else 0 if "/p" in small else 30
    letters = re.findall(r"/([a-z]+)", small)
    if "a" in letters:
        done = run("systemctl", "poweroff", "--when=cancel", quiet=True)
        return done.returncode and fail(done.stderr.strip())
    if "l" in letters:
        return run("loginctl", "terminate-session", os.environ.get("XDG_SESSION_ID", "")).returncode
    if "h" in letters:
        return run("systemctl", "suspend").returncode
    if "i" in letters:
        return shell.spawn(["maxos-shell", "power"])
    how = "reboot" if "r" in letters or "g" in letters or "o" in letters else "poweroff" if set(letters) & {"s", "sg", "p"} else ""
    if not how:
        return fail("Usage: shutdown [/s | /r | /l | /h | /a | /p | /o] [/t seconds]\n\n  /s  Shut down      /r  Restart        /l  Sign out\n  /h  Sleep          /a  Stop a shutdown that was planned\n  /p  Shut down now  /t  Seconds to wait, 30 if left out")
    options = ["--firmware-setup"] if "fw" in letters else []
    if seconds:
        done = run("systemctl", how, *options, f"--when=+{seconds}s", quiet=True)
        if done.returncode == 0:
            out(f"MaxOS will {'restart' if how == 'reboot' else 'shut down'} in {seconds} seconds. To stop it:  shutdown /a\n")
    else:
        done = run("systemctl", how, *options)
    return fail(done.stderr.strip()) if done.returncode else 0


def tool_logoff(shell, text):
    return tool_shutdown(shell, " /l")


def tool_tzutil(shell, text):
    small = text.strip().lower()
    if small.startswith("/l"):
        out(get("timedatectl", "list-timezones"))
    elif small.startswith("/s"):
        return shell.spawn(["timedatectl", "set-timezone", names_of(text)[-1]])
    else:
        out((os.readlink("/etc/localtime").split("zoneinfo/")[-1] if os.path.islink("/etc/localtime") else "UTC") + "\n")
    return 0


# ---------------------------------------------------------------- tasks at set times

def tool_schtasks(shell, text):
    found, _ = options_of(text, ("tn", "tr", "sc", "st", "mo", "d", "ru", "fo", "sd"))
    folder = (os.environ.get("XDG_CONFIG_HOME") or paths.HOME + "/.config") + "/systemd/user"
    title = (found.get("tn") or [""])[0].strip("\\")
    unit = "task-" + re.sub(r"[^\w.-]", "-", title)
    if "create" in found:
        command, every, at, step = (found.get(k, [d])[0] for k, d in (("tr", ""), ("sc", "daily"), ("st", "00:00"), ("mo", "1")))
        if not title or not command:
            return fail("ERROR: Invalid syntax. /TN name and /TR command are needed.")
        every = every.lower()
        when = {"minute": f"*:0/{step}", "hourly": "hourly" if step == "1" else f"0/{step}:00", "daily": f"*-*-* {at}", "weekly": f"{(found.get('d') or ['Mon'])[0].capitalize()} *-*-* {at}", "monthly": f"*-*-{(found.get('d') or ['1'])[0]} {at}", "once": f"*-*-* {at}"}.get(every)
        os.makedirs(folder, exist_ok=True)
        line = command.replace("%", "%%").replace("\\", "\\\\").replace('"', '\\"')
        with open(f"{folder}/{unit}.service", "w", encoding="utf-8") as f:
            f.write(f'[Unit]\nDescription={title}\n\n[Service]\nType=oneshot\nExecStart=/usr/bin/maxsh -c "{line}"\n')
        with open(f"{folder}/{unit}.timer", "w", encoding="utf-8") as f:
            f.write(f"[Unit]\nDescription={title}\n\n[Timer]\n" + (f"OnCalendar={when}\nPersistent=true\n" if when else "OnStartupSec=10\n") + "\n[Install]\nWantedBy=timers.target\n")
        run("systemctl", "--user", "daemon-reload")
        done = run("systemctl", "--user", "enable", "--now", unit + ".timer")
        if done.returncode:
            return fail(done.stderr.strip())
        out(f'SUCCESS: The scheduled task "{title}" has successfully been created.\n')
        return 0
    if "delete" in found or "run" in found or "end" in found:
        if not os.path.exists(f"{folder}/{unit}.timer"):
            return fail("ERROR: The specified task name does not exist in the system.")
        if "delete" in found:
            run("systemctl", "--user", "disable", "--now", unit + ".timer")
            for ending in ("timer", "service"):
                os.unlink(f"{folder}/{unit}.{ending}")
            run("systemctl", "--user", "daemon-reload")
            out(f'SUCCESS: The scheduled task "{title}" was successfully deleted.\n')
        else:
            run("systemctl", "--user", "start" if "run" in found else "stop", "--no-block", unit + ".service")
            out(f'SUCCESS: Attempted to {"run" if "run" in found else "end"} the scheduled task "{title}".\n')
        return 0
    form = (found.get("fo") or ["table"])[0].lower()
    if form == "table":
        out("\nTaskName                                 Next Run Time          Status\n======================================== ====================== ===============\n")
    elif form == "csv":
        out('"TaskName","Next Run Time","Status"\n')
    for scope in ([], ["--user"]):
        for t in data("systemctl", *scope, "list-timers", "--all", "--output=json"):
            name = t["unit"].removesuffix(".timer").removeprefix("task-")
            if title and title.lower() not in name.lower():
                continue
            when = time.strftime("%m/%d/%Y %I:%M:%S %p", time.localtime(t["next"] / 1e6)) if t.get("next") else "N/A"
            if form == "list":
                out(f"\nTaskName:      {name}\nNext Run Time: {when}\nStatus:        Ready\n")
            else:
                out(f'"{name}","{when}","Ready"\n' if form == "csv" else f"{name[:40]:<40} {when:<22} Ready\n")
    return 0


# ---------------------------------------------------------------- rights and checks

def tool_icacls(shell, text):
    words = names_of(text)
    if not words:
        return fail("Type a file:  icacls FILE")
    if len(words) > 1:
        return 1 if explain("icacls") else 1
    import grp
    some = matches(words[0], everything=True)
    if not some:
        return fail(f"{words[0]}: {NOT_FOUND}\nSuccessfully processed 0 files; Failed processing 1 files", 2)
    for path in some:
        info = os.stat(path)

        def rights(bits):
            return "(F)" if bits & 2 and bits & 4 else "(RX)" if bits & 5 == 5 else "(R)" if bits & 4 else "(N)"
        try:
            group = grp.getgrgid(info.st_gid).gr_name
        except KeyError:
            group = str(info.st_gid)
        shown = paths.to_windows(path) if len(some) > 1 else words[0]
        lead = " " * (len(shown) + 1)
        out(f"{shown} {user_name(info.st_uid)}:{rights(info.st_mode >> 6)}\n{lead}{group}:{rights(info.st_mode >> 3)}\n{lead}Everyone:{rights(info.st_mode)}\n\n")
    out(f"Successfully processed {len(some)} files; Failed processing 0 files\n")
    return 0


def tool_takeown(shell, text):
    found, _ = options_of(text, ("f", "u", "p", "d"))
    if not found.get("f"):
        return fail("ERROR: Invalid syntax. Specify a file:  takeown /f FILE")
    path = real(found["f"][0])
    return shell.spawn(["sudo", "chown", *(["-R"] if "r" in found else []), paths.USER, path])


def tool_runas(shell, text):
    words = names_of(text)
    command = [w for w in words if not w.startswith("/")]
    user = next((w[6:] for w in words if w.lower().startswith("/user:")), "Administrator").split("\\")[-1]
    if not command:
        return fail("RUNAS USAGE:  runas /user:Administrator program")
    if user.lower() in ("administrator", "admin", "root"):
        return shell.spawn(["sudo", "maxsh", "-c", " ".join(command)])
    return shell.spawn(["sudo", "-u", user, "maxsh", "-c", " ".join(command)])


def tool_certutil(shell, text):
    words = names_of(text)
    how = words[0].lower().lstrip("-/") if words else ""
    try:
        if how == "hashfile" and len(words) > 1:
            import hashlib
            kind = (words[2] if len(words) > 2 else "SHA1").upper()
            h = hashlib.new(kind.lower())
            with open(real(words[1]), "rb") as f:
                while block := f.read(1 << 20):
                    h.update(block)
            out(f"{kind} hash of {words[1]}:\n{h.hexdigest()}\nCertUtil: -hashfile command completed successfully.\n")
            return 0
        if how in ("encode", "decode") and len(words) > 2:
            import base64
            with open(real(words[1]), "rb") as f:
                content = f.read()
            if how == "encode":
                text64 = base64.encodebytes(content).decode().replace("\n", "")
                result = ("-----BEGIN CERTIFICATE-----\n" + "\n".join(text64[i:i + 64] for i in range(0, len(text64), 64)) + "\n-----END CERTIFICATE-----\n").encode()
            else:
                result = base64.b64decode(re.sub(rb"-----[^\n]*-----|\s", b"", content))
            with open(real(words[2]), "wb") as f:
                f.write(result)
            out(f"Input Length = {len(content)}\nOutput Length = {len(result)}\nCertUtil: -{how} command completed successfully.\n")
            return 0
    except (OSError, ValueError) as problem:
        return fail(f"CertUtil: -{how} command FAILED: {problem}", 2)
    return 1 if explain("certutil") else 1


def left_out():
    """The files that MaxOS keeps out when a package is unpacked, as a test for a path"""
    import fnmatch
    rules = []
    for path in ["/etc/dpkg/dpkg.cfg", *sorted(glob.glob("/etc/dpkg/dpkg.cfg.d/*"))]:
        try:
            with open(path, encoding="utf-8") as f:
                rules += [(m[1] == "exclude", re.compile(fnmatch.translate(m[2]))) for m in re.finditer(r"(?m)^\s*path-(exclude|include)\s*=\s*(\S+)", f.read())]
        except OSError:
            pass
    return lambda path: next((exclude for exclude, pattern in reversed(rules) if pattern.match(path)), False)  # the last one counts


def tool_sfc(shell, text):
    if "/scannow" not in text.lower() and "/verifyonly" not in text.lower():
        return fail("sfc /scannow   checks the files of MaxOS")
    out("\nBeginning system scan.  This process will take some time.\n\n")
    bad = [line for line in get("dpkg", "--verify").splitlines() if " c /" not in line and re.match(r"..5|missing", line)]
    # MaxOS leaves these out on purpose. Programs that log something make their folder again.
    unused = left_out()
    bad = [line for line in bad if not (line.startswith("missing") and (unused(line.split()[-1]) or re.match(r"/usr/share/(doc|man|info|help|lintian|locale|gtk-doc)/|/var/log/|/var/lib/apt/lists/", line.split()[-1])))]
    if not bad:
        out("MaxOS did not find any integrity violations.\n")
        return 0
    out("These files are not as they were delivered:\n" + "".join(f"  {line.split()[-1]}\n" for line in bad))
    out("To install the package of a file again:  sudo apt install --reinstall $(dpkg -S FILE | cut -d: -f1)\n")
    return 1


def tool_chkdsk(shell, text):
    found, names = switches(text)
    path = real(names[0] + ("\\" if re.fullmatch(r"[A-Za-z]:", names[0]) else "")) if names else "/"
    kind, device = (get("findmnt", "-no", "FSTYPE,SOURCE", "-T", path).split() + ["", ""])[:2]
    if not kind:
        return fail("Cannot open volume for direct access.")
    space = os.statvfs(path)
    total, free = space.f_blocks * space.f_frsize // 1024, space.f_bfree * space.f_frsize // 1024
    out(f"The type of the file system is {kind.upper()}.\nVolume {device.split('[')[0]}\n\n{commas(total):>16} KB total disk space.\n{commas(total - free):>16} KB in use.\n{commas(free):>16} KB available on disk.\n\n")
    if set(found) & {"F", "R", "X"}:
        explain("chkdsk")
        return 1
    if kind == "btrfs":
        bad = [line for line in get("btrfs", "device", "stats", path).splitlines() if not line.endswith(" 0") and line.strip()]
        out("Windows has scanned".replace("Windows", "MaxOS") + " the file system and found no problems.\n" if not bad else "The drive has reported errors:\n" + "\n".join(bad) + "\n")
        return 1 if bad else 0
    out("This was a read-only look. To check and repair a drive, unmount it and use Disks.\n")
    return 0


def tool_wevtutil(shell, text):
    words = names_of(text)
    if words and words[0].lower() in ("qe", "query-events"):
        count = re.search(r"/c:(\d+)", text, re.I)
        return shell.spawn(["journalctl", "--no-pager", "-r", "-n", count[1] if count else "20", *(["-k"] if len(words) > 1 and words[1].lower() == "system" else [])])
    if words and words[0].lower() in ("el", "enum-logs"):
        out("Application\nSecurity\nSystem\n")
        return 0
    return tool_help(shell, "wevtutil") or 1


def tool_openfiles(shell, text):
    out("\nFiles opened by programs of this account:\n\nPID    Process Name         Open File\n====== ==================== ==================================================\n")
    for p in processes():
        if p["uid"] != os.getuid():
            continue
        try:
            targets = {os.readlink(f"/proc/{p['pid']}/fd/{fd}") for fd in os.listdir(f"/proc/{p['pid']}/fd")}
        except OSError:
            continue
        for path in sorted(t for t in targets if t.startswith("/") and not t.startswith(("/dev", "/proc", "/memfd", "/run", "/sys", "/tmp/.")) and os.path.isfile(t)):
            out(f"{p['pid']:<6} {p['name'][:20]:<20} {path}\n")
    return 0


# ---------------------------------------------------------------- wmic

CLASSES = {"win32_operatingsystem": "os", "win32_processor": "cpu", "win32_bios": "bios", "win32_computersystem": "computersystem", "win32_computersystemproduct": "csproduct", "win32_logicaldisk": "logicaldisk", "win32_process": "process",
           "win32_diskdrive": "diskdrive", "win32_videocontroller": "videocontroller", "win32_physicalmemory": "memorychip", "win32_baseboard": "baseboard", "win32_networkadapter": "nic", "win32_service": "service", "win32_useraccount": "useraccount"}


def tool_facts(shell, text):
    """For PowerShell's Get-CimInstance"""
    name = text.strip().lower()
    rows = facts(CLASSES.get(name, name))
    out(json.dumps(rows) + "\n")
    return 0


def tool_wmic(shell, text):
    words = text.replace("/", " /").split()
    small = [w.lower() for w in words]
    if small[:1] == ["path"]:
        small = small[1:]
    name = CLASSES.get(small[0] if small else "", small[0] if small else "")
    rows = facts(name)
    if rows is None:
        return 1 if explain("wmic") else 1
    where = re.search(r"where\s+\(?\"?\s*(\w+)\s*(=|like)\s*['\"]?([^'\")]*)", text, re.I)
    if where:
        fits = wild(where[3].replace("%", "*"))
        rows = [r for r in rows if fits.match(str(next((v for k, v in r.items() if k.lower() == where[1].lower()), "")))]
    if name == "process" and re.search(r"\b(delete|call\s+terminate)\b", text, re.I):
        for r in rows if where else []:
            os.kill(int(r["ProcessId"]), signal.SIGTERM)
        return 0
    get_ = re.search(r"\bget\s+([\w,\s]+?)(?=\s*/|\Z)", text, re.I)
    wanted = [w.lower() for w in re.split(r"[\s,]+", get_[1].strip())] if get_ else None
    if wanted:
        rows = [{k: v for k, v in r.items() if k.lower() in wanted} for r in rows]
        if rows and not rows[0]:
            return fail("Invalid query")
    if not rows:
        out("No Instance(s) Available.\n")
        return 0
    if re.search(r"/value|/format:list", text, re.I):
        out("".join("\n\n" + "".join(f"{k}={v}\n" for k, v in r.items()) for r in rows) + "\n\n")
    elif re.search(r"/format:csv", text, re.I):
        out("\nNode," + ",".join(rows[0]) + "\n" + "".join(",".join([os.uname().nodename.upper(), *map(str, r.values())]) + "\n" for r in rows))
    else:
        widths = {k: max(len(k), *(len(str(r[k])) for r in rows)) + 2 for k in rows[0]}
        out("".join(k.ljust(w) for k, w in widths.items()) + "\n" + "".join("".join(str(r[k]).ljust(w) for k, w in widths.items()) + "\n" for r in rows) + "\n")
    return 0


def facts(name):
    """The rows of a WMI class, as far as MaxOS has them. Also used by Get-CimInstance."""
    m = memory()
    if name == "os":
        title, version = release()
        up = float(read("/proc/uptime", "0").split()[0])
        return [{"Caption": title, "Version": version, "BuildNumber": os.uname().release, "OSArchitecture": "64-bit", "CSName": os.uname().nodename.upper(), "FreePhysicalMemory": m["MemAvailable"], "TotalVisibleMemorySize": m["MemTotal"],
                 "LastBootUpTime": time.strftime("%Y%m%d%H%M%S.000000", time.localtime(time.time() - up)), "Status": "OK", "SystemDirectory": "C:\\Windows\\system32"}]
    if name == "cpu":
        text = read("/proc/cpuinfo")
        cores = {(a, b) for a, b in re.findall(r"(?s)physical id\s*:\s*(\d+).*?core id\s*:\s*(\d+)", text)}
        try:
            speed = int(read("/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq", "0")) // 1000
        except ValueError:
            speed = 0
        speed = speed or int(float((re.search(r"cpu MHz\s*:\s*([\d.]+)", text) or [0, "0"])[1]))
        return [{"Name": cpu_name(), "Manufacturer": (re.search(r"vendor_id\s*:\s*(\S+)", text) or [0, ""])[1], "NumberOfCores": len(cores) or os.cpu_count(), "NumberOfLogicalProcessors": os.cpu_count(), "MaxClockSpeed": speed, "Architecture": 9,
                 "LoadPercentage": min(100, int(os.getloadavg()[0] * 100 / (os.cpu_count() or 1)))}]
    if name == "bios":
        return [{"Manufacturer": dmi("bios_vendor"), "SMBIOSBIOSVersion": dmi("bios_version"), "ReleaseDate": dmi("bios_date"), "SerialNumber": dmi("product_serial") or "Only for administrators: sudo dmidecode -s system-serial-number"}]
    if name in ("computersystem", "csproduct"):
        return [{"Name": os.uname().nodename.upper() if name == "computersystem" else dmi("product_name"), "Manufacturer": dmi("sys_vendor"), "Vendor": dmi("sys_vendor"), "Model": dmi("product_name"), "TotalPhysicalMemory": m["MemTotal"] * 1024, "UserName": f"{os.uname().nodename.upper()}\\{paths.USER}", "SystemType": "x64-based PC"}]
    if name == "baseboard":
        return [{"Manufacturer": dmi("board_vendor"), "Product": dmi("board_name"), "Version": dmi("board_version")}]
    if name == "logicaldisk":
        rows = []
        for letter, where in {"C": "/", **paths.drives()}.items():
            try:
                space = os.statvfs(where)
            except OSError:
                continue
            kind = get("findmnt", "-no", "FSTYPE", "-T", where).strip()
            rows.append({"Caption": letter + ":", "Name": letter + ":", "DeviceID": letter + ":", "DriveType": 3, "FileSystem": kind.upper(), "FreeSpace": space.f_bavail * space.f_frsize, "Size": space.f_blocks * space.f_frsize, "VolumeName": "MaxOS" if letter == "C" else os.path.basename(where)})
        return rows
    if name == "diskdrive":
        found = data("lsblk", "-dJb", "-o", "NAME,MODEL,SIZE,TYPE,TRAN,SERIAL")
        return [{"Caption": d.get("model") or d["name"], "DeviceID": "/dev/" + d["name"], "Model": d.get("model") or d["name"], "InterfaceType": (d.get("tran") or "").upper(), "Size": d["size"], "Status": "OK"} for d in (found or {"blockdevices": []})["blockdevices"] if d["type"] == "disk" and not d["name"].startswith("zram")]
    if name == "videocontroller":
        rows = []
        for line in get("lspci", "-mm").splitlines():
            parts = re.findall(r'"([^"]*)"', line)
            if len(parts) > 2 and re.search("VGA|3D|Display", parts[0]):
                rows.append({"Name": f"{parts[1]} {parts[2]}", "AdapterCompatibility": parts[1], "Status": "OK"})
        return rows
    if name == "memorychip":
        return [{"Capacity": m["MemTotal"] * 1024, "BankLabel": "All"}]
    if name == "process":
        return [{"Name": p["name"], "ProcessId": p["pid"], "ParentProcessId": p["parent"], "WorkingSetSize": p["memory"] * 1024, "CommandLine": p["command"]} for p in processes()]
    if name == "nic":
        return [{"Name": device_title(c["name"]), "MACAddress": c["mac"].replace("-", ":"), "NetConnectionID": c["name"], "NetEnabled": str(c["up"]).upper()} for c in adapters()]
    if name == "service":
        rows = []
        for line in get("systemctl", "list-units", "--type=service", "--all", "--no-legend", "--plain").splitlines():
            unit, _, active, _, *about = line.split(None, 4)
            rows.append({"Name": unit.removesuffix(".service"), "State": "Running" if active == "active" else "Stopped", "DisplayName": "".join(about)})
        return rows
    if name == "useraccount":
        import pwd
        return [{"Name": p.pw_name, "FullName": p.pw_gecos.split(",")[0], "SID": p.pw_uid} for p in pwd.getpwall() if 1000 <= p.pw_uid < 60000]
    return None


# ---------------------------------------------------------------- apps

WINGET = {"microsoft.visualstudiocode": "code", "google.chrome": "google-chrome", "videolan.vlc": "vlc", "7zip.7zip": "7zip", "notepad++.notepad++": "notepad++", "git.git": "git", "python.python": "python3", "openjs.nodejs": "nodejs",
          "mozilla.firefox": "firefox", "valve.steam": "steam", "discord.discord": "discord", "spotify.spotify": "spotify", "obsproject.obsstudio": "obs-studio", "gimp.gimp": "gimp", "thedocumentfoundation.libreoffice": "libreoffice",
          "microsoft.powershell": "powershell", "blenderfoundation.blender": "blender", "audacity.audacity": "audacity", "inkscape.inkscape": "inkscape", "zoom.zoom": "zoom", "slacktechnologies.slack": "slack"}


def tool_winget(shell, text):
    """winget and choco lines become lines for "app"."""
    words, plain, quiet = names_of(text), [], False
    while words:
        word = words.pop(0)
        small = word.lower()
        if small in ("--id", "--name", "-q", "--query") and words:
            plain.append(words.pop(0))
        elif small in ("--source", "-s", "--version", "-v", "--scope", "--location", "-l", "--override", "--params") and words:
            words.pop(0)
        elif small in ("-y", "-h", "--silent", "--accept-package-agreements", "--accept-source-agreements", "--yes", "--confirm"):
            quiet = True
        elif not small.startswith("-"):
            plain.append(word)
        elif small in ("--all", "-r", "--recurse"):
            plain.append("--all")
    how = plain.pop(0).lower() if plain else ""
    verb = {"install": "install", "add": "install", "uninstall": "remove", "remove": "remove", "rm": "remove", "upgrade": "update", "update": "update", "search": "search", "find": "search", "list": "list", "ls": "list", "show": "info", "view": "info", "info": "info", "outdated": "update"}.get(how)
    if not verb:
        out("On MaxOS, one command handles apps from every source:\n\n  app install NAME    app remove NAME    app update    app search WORD    app list\n\nwinget and choco lines with the same words work as well.\n")
        return 0 if not how else 1
    names = []
    for name in plain:
        if name in ("--all", "all") and verb == "update":
            continue
        known = WINGET.get(name.lower()) or next((v for k, v in WINGET.items() if name.lower().startswith(k + ".")), None)
        names.append(known or (name.split(".")[-1].lower() if re.fullmatch(r"[\w+-]+(\.[\w+-]+)+", name) else name))
    if verb == "update" and how in ("upgrade", "outdated") and not names and "--all" not in plain and "all" not in plain:
        return shell.spawn(["app", "update", "--list"])
    return shell.spawn(["app", verb, *(["--yes"] if quiet else []), *names])


# ---------------------------------------------------------------- Windows' own tools for apps

def tool_reg(shell, text):
    return shell.spawn(["maxos-wine", "tool", "reg", *names_of(text)])


def tool_msiexec(shell, text):
    words = names_of(text)
    return shell.spawn(["maxos-wine", "tool", "msiexec", *[paths.to_windows(real(w)) if paths.is_windows(w) or os.path.exists(w) and not w.startswith("/") else w for w in words]])


def tool_regsvr32(shell, text):
    return shell.spawn(["maxos-wine", "tool", "regsvr32", *names_of(text)])


def tool_rundll32(shell, text):
    small = text.lower()
    if "lockworkstation" in small:
        return shell.spawn(["maxos-shell", "do", "lock"])
    if "powrprof" in small:
        return run("systemctl", "suspend").returncode
    if "shell32" in small and "control_rundll" in small:
        return shell.spawn(["maxos-settings"], wait_for_it=False)
    return shell.spawn(["maxos-wine", "tool", "rundll32", *names_of(text)])


def tool_msg(shell, text):
    words = [w for w in names_of(text) if not w.startswith("/")]
    return shell.spawn(["notify-send", "Message from " + paths.USER, " ".join(words[1:])]) if len(words) > 1 else fail("Usage: msg * TEXT")


def tool_print(shell, text):
    words = [w for w in names_of(text) if not w.lower().startswith("/d")]
    return shell.spawn(["lp", *[real(w) for w in words]]) if words else fail("PRINT queue is empty")


def program_place(name):
    """Where a command lives that is part of this terminal."""
    small = re.sub(r"\.exe\Z", "", name.lower())
    return [f"/usr/lib/maxos/winbin/{small}"] if small in TOOLS or table().get(small, ("",))[0] in ("win",) else []


TOOLS = {
    "arp": tool_arp, "cacls": tool_icacls, "certutil": tool_certutil, "chcp": tool_chcp, "chkdsk": tool_chkdsk, "choco": tool_winget, "choice": tool_choice, "cmd": tool_cmd, "doskey": tool_doskey, "driverquery": tool_driverquery,
    "explain": tool_explain, "facts": tool_facts, "getmac": tool_getmac, "help": tool_help, "hostname": tool_hostname, "icacls": tool_icacls, "ipconfig": tool_ipconfig, "label": tool_label, "logoff": tool_logoff, "mode": tool_mode, "msg": tool_msg,
    "msiexec": tool_msiexec, "net": tool_net, "net1": tool_net, "netsh": tool_netsh, "netstat": tool_netstat, "nslookup": tool_nslookup, "openfiles": tool_openfiles, "pathping": tool_tracert, "ping": tool_ping, "powercfg": tool_powercfg,
    "powershell": tool_powershell, "pwsh": tool_powershell, "print": tool_print, "qprocess": tool_tasklist, "query": tool_query, "quser": tool_query, "reg": tool_reg, "regsvr32": tool_regsvr32, "route": tool_route, "runas": tool_runas,
    "rundll32": tool_rundll32, "sc": tool_sc, "schtasks": tool_schtasks, "setx": tool_setx, "sfc": tool_sfc, "shutdown": tool_shutdown, "subst": tool_subst, "systeminfo": tool_systeminfo, "takeown": tool_takeown,
    "taskkill": tool_taskkill, "tasklist": tool_tasklist, "timeout": tool_timeout, "tracert": tool_tracert, "tskill": tool_tskill, "tzutil": tool_tzutil, "wevtutil": tool_wevtutil, "whoami": tool_whoami, "winget": tool_winget,
    "wmic": tool_wmic, "wsl": tool_wsl,
}
