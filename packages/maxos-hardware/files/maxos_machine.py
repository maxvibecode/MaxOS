# SPDX-License-Identifier: GPL-3.0-or-later
"""What this computer is made of, and what fits it.

facts() looks at the computer. Everything else only computes from these facts, so that
test/matrix.py can ask the same questions about computers that aren't here. Nothing in here
favours a model: cards are judged by what their driver says it can do (maxos-vulkan) and
by how fast they really draw (maxos-gpu)."""
import json
import os
import re
import subprocess

NVIDIA, AMD, INTEL, BROADCOM = 0x10DE, 0x1002, 0x8086, 0x14E4
# QEMU (three makers' numbers), VMware, VirtualBox, Hyper-V, Parallels
VIRTUAL = {0x1AF4, 0x1234, 0x1B36, 0x15AD, 0x80EE, 0x1414, 0x1AB8}
SOFTWARE = re.compile("llvmpipe|softpipe|swrast|software", re.I)
# Kernel drivers that only show a picture, without 3D
PICTURE_ONLY = {"bochs-drm", "bochs", "cirrus", "cirrus-qemu", "qxl", "ast", "mgag200", "gma500", "simple-framebuffer", "efifb", "vesafb", "hyperv_drm"}

LEVELS = (
    (4, "avx512f avx512bw avx512cd avx512dq avx512vl"),
    (3, "avx avx2 bmi1 bmi2 f16c fma abm movbe"),
    (2, "cx16 lahf_lm popcnt sse4_1 sse4_2 ssse3"),
)
# Broadcom Wi-Fi chips that no driver in the kernel can use
WL_ONLY = {0x4315, 0x4353, 0x4357, 0x4358, 0x4359, 0x4360, 0x4365, 0x4352, 0x43A0, 0x43B1, 0x432B, 0x432C, 0x432D, 0xA8D8}


def read(path, otherwise=""):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return otherwise


# --- Looking at the computer ----------------------------------------------------------

def level(flags):
    """The x86-64 level of a processor, 1 to 4."""
    flags = set(flags)
    found = 1
    for number, needed in reversed(LEVELS):
        if not set(needed.split()) <= flags:
            break
        found = number
    return found


def cpu():
    blocks = read("/proc/cpuinfo").split("\n\n")
    first = dict(re.findall(r"(?m)^([^\t:]+)\t*: ?(.*)$", blocks[0]))
    cores = {tuple(re.findall(r"(?m)^(?:physical id|core id)\t*: (\d+)", b)) for b in blocks if b.strip()}
    flags = first.get("flags", "").split()
    name = re.sub(r"\((R|TM|r|tm)\)|\bCPU\b|\bProcessor\b|with Radeon.*|@.*|\d+-Core", " ", first.get("model name", ""))
    return {"name": " ".join(name.split()) or "Unknown processor", "threads": len([b for b in blocks if b.strip()]), "cores": max(1, len(cores)), "level": level(flags), "avx": "avx" in flags, "virtual": "hypervisor" in flags}


def names():
    """Finds the name of a PCI device in the list of pci-ids."""
    lines = []
    for path in ("/usr/share/misc/pci.ids", "/usr/share/hwdata/pci.ids"):
        if os.path.exists(path):
            with open(path, encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
            break
    start = {line[:4].lower(): i for i, line in enumerate(lines) if line[:1] not in "\t#\n" and line[4:6] == "  "}

    def find(vendor, device):
        i = start.get(f"{vendor:04x}")
        if i is None:
            return ""
        for line in lines[i + 1:]:
            if line[:1] != "\t":
                break
            if line[1:5] == f"{device:04x}":
                inside = re.search(r"\[(.+)\]", line)
                return inside[1] if inside else line[5:].strip()
        return ""
    return find


def driver(path):
    link = path + "/driver"
    return os.path.basename(os.readlink(link)) if os.path.islink(link) else ""


def pci():
    root = "/sys/bus/pci/devices"
    find = names()
    for slot in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        path = f"{root}/{slot}"
        kind = int(read(path + "/class", "0"), 16) >> 8
        if kind >> 8 not in (0x01, 0x02, 0x03, 0x04, 0x0D):
            continue
        vendor, device = int(read(path + "/vendor", "0"), 16), int(read(path + "/device", "0"), 16)
        yield {"slot": slot, "path": path, "class": kind, "vendor": vendor, "device": device, "name": find(vendor, device), "driver": driver(path)}


def vulkan():
    """What the graphics drivers say they can do for games."""
    try:
        said = subprocess.run(["/usr/lib/maxos/maxos-vulkan"], capture_output=True, text=True, timeout=20, check=False).stdout
        return json.loads(said or "[]")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []


def cards(devices, answers):
    """The graphics cards, each with the answer of its Vulkan driver."""
    found = []
    left = [a for a in answers if a["type"] != "cpu"]
    for d in devices:
        if d["class"] >> 8 != 0x03:
            continue
        answer = next((a for a in left if a.get("slot") == d["slot"]), None) or next((a for a in left if "slot" not in a and (a["vendor"], a["device"]) == (d["vendor"], d["device"])), None)
        if answer:
            left.remove(answer)
        memory = int(read(d["path"] + "/mem_info_vram_total", "0") or 0) >> 20
        screens = 0
        for card in os.listdir(d["path"] + "/drm") if os.path.isdir(d["path"] + "/drm") else []:
            folder = f"{d['path']}/drm/{card}"
            if card.startswith("card"):
                screens += sum(read(f"{folder}/{c}/status") == "connected" for c in os.listdir(folder) if c.startswith("card"))
        found.append({"slot": d["slot"], "vendor": d["vendor"], "device": d["device"], "name": card_name(d, answer), "driver": d["driver"], "boot": read(d["path"] + "/boot_vga") == "1", "memory": memory or (answer or {}).get("memory", 0), "screens": screens, "vulkan": answer})
    return found


def card_name(d, answer):
    maker = {NVIDIA: "NVIDIA", AMD: "AMD", INTEL: "Intel"}.get(d["vendor"], "")
    name = re.sub(r"\s*\((RADV|NVK|Zink|TM|R|tm|r|Dawn)[^)]*\)", "", answer["name"]) if answer else d["name"]
    name = re.sub(r"\s+Graphics$", " Graphics", name).split(" / ")[0].strip()
    if not name:
        return f"{maker or 'Unknown'} graphics ({d['vendor']:04x}:{d['device']:04x})"
    return name if not maker or maker.lower() in name.lower() else f"{maker} {name}"


def secure_boot():
    try:
        with open("/sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c", "rb") as f:
            return f.read()[-1:] == b"\x01"
    except OSError:
        return False


def facts():
    seen = dict(line.split("=", 1) for line in read("/run/maxos/hardware").splitlines() if "=" in line)
    devices = list(pci())
    memory = int(seen.get("memory") or 0) or int(re.search(r"MemTotal: *(\d+)", read("/proc/meminfo", "MemTotal: 0"))[1]) // 1024
    power = [read(f"/sys/class/power_supply/{n}/type") + ":" + read(f"/sys/class/power_supply/{n}/scope") for n in os.listdir("/sys/class/power_supply")] if os.path.isdir("/sys/class/power_supply") else []
    renderer = seen.get("renderer", "")
    found = cards(devices, vulkan())
    for card in found:  # what the desktop measured counts for the card that shows it
        card["gl"] = card["boot"] and renderer not in ("", "none") and not SOFTWARE.search(renderer)
    return {
        "cpu": cpu(),
        "memory": memory,
        "firmware": "uefi" if os.path.isdir("/sys/firmware/efi") else "bios",
        "secure_boot": secure_boot(),
        "laptop": read("/sys/class/dmi/id/chassis_type") in ("8", "9", "10", "11", "14", "30", "31", "32") or "Battery:" in power,
        "cards": found,
        "others": [{k: d[k] for k in ("slot", "class", "vendor", "device", "name", "driver")} for d in devices if d["class"] >> 8 != 0x03],
        "profile": read("/run/maxos/profile", "balanced"),
        "renderer": renderer,
        "speed": int(seen.get("speed") or 0),
        "live": os.path.isdir("/run/live"),
    }


# --- What fits it ---------------------------------------------------------------------

def works(card):
    """Whether a card has a driver that can do more than show a picture. The cards of virtual
    machines (QEMU, VMware, VirtualBox, Hyper-V, Parallels) only can when the host lends them 3D."""
    if card["vendor"] in VIRTUAL and not card["vulkan"] and not card.get("gl"):
        return False
    return bool(card["driver"]) and card["driver"] not in PICTURE_ONLY and not card["driver"].startswith("vfio")


def direct3d(card):
    """How Direct3D gets to this card: {"11": mode for Direct3D 8 to 11, "12": mode for 12}."""
    can = (card or {}).get("vulkan") or {}
    eleven = "dxvk" if can.get("dxvk") else "dxvk1" if can.get("dxvk1") else "opengl"
    # VKD3D-Proton shares the windows of DXVK, Wine's own Direct3D 12 those of Wine's own dxgi
    return {"11": eleven, "12": "vkd3d-proton" if can.get("vkd3d") and eleven == "dxvk" else "vkd3d" if can and eleven == "opengl" else "none"}


def dedicated(card):
    can = card.get("vulkan") or {}
    if can.get("type") in ("discrete", "integrated"):
        return can["type"] == "discrete"
    return card["vendor"] == NVIDIA or not card["slot"].startswith("0000:00:")


def slowed(card):
    """The free driver can't raise the clock of NVIDIA cards older than GeForce 16."""
    return card["vendor"] == NVIDIA and card["driver"] == "nouveau" and card["device"] < 0x1E00


def rank(card):
    """Orders the cards of one computer for games. What a card can run counts most."""
    if not works(card):
        return 0
    how = {"dxvk": 30, "dxvk1": 20, "opengl": 10}[direct3d(card)["11"]]
    return how + (0 if slowed(card) else 5 if dedicated(card) else 2) + min(card["memory"] / 8192, 4)


def desktop_card(machine):
    usable = [c for c in machine["cards"] if works(c)]
    return next((c for c in usable if c["boot"]), None) or next((c for c in usable if c["screens"]), None) or (usable[0] if usable else None)


def game_card(machine, wish="auto"):
    """The card games use: the best one, or the one chosen in Settings while it is there."""
    usable = [c for c in machine["cards"] if works(c)]
    chosen = next((c for c in usable if c["slot"] == wish), None)
    return chosen or max(usable, key=rank, default=None)


def environment(machine, wish="auto"):
    """What a program must be told so that it uses the card for games and not the one of the desktop."""
    card, desktop = game_card(machine, wish), desktop_card(machine)
    if card is None or card is desktop:
        return {}
    if card["driver"] == "nvidia":
        return {"__NV_PRIME_RENDER_OFFLOAD": "1", "__VK_LAYER_NV_optimus": "NVIDIA_only", "__GLX_VENDOR_LIBRARY_NAME": "nvidia"}
    return {"DRI_PRIME": "pci-" + re.sub("[:.]", "_", card["slot"]) + "!"}


def nvidia_series(device):
    """The series of NVIDIA's own driver for a card. Older cards get no driver from NVIDIA any more."""
    if device >= 0x1E00:
        return "current"  # GeForce 16, RTX 20 and newer
    if device >= 0x1340:
        return "580"  # GeForce 750, 900, 1000 and Titan V: the last series that knows them
    return None


def drivers(machine):
    """One entry per device that has something to say. state: good, better, basic, missing."""
    result = []
    for card in machine["cards"]:
        entry = {"id": card["slot"], "kind": "graphics", "name": card["name"], "driver": card["driver"], "state": "good", "text": "", "offer": None}
        series = nvidia_series(card["device"]) if card["vendor"] == NVIDIA else None
        if card["driver"].startswith("vfio"):
            entry["text"] = "This card is set aside for a virtual machine."
        elif card["driver"] == "nvidia":
            entry["text"] = "NVIDIA's driver is installed."
        elif series:
            entry["state"] = "better" if card["driver"] == "nouveau" else "missing"
            entry["offer"] = "nvidia-" + series
            entry["text"] = "The built-in driver runs this card at its lowest speed. NVIDIA's driver makes games many times faster." if slowed(card) else "The built-in driver works. NVIDIA's driver is faster in most games." if card["driver"] == "nouveau" else "This card needs NVIDIA's driver."
        elif card["vendor"] in VIRTUAL:
            entry["text"] = "The graphics card of a virtual machine, with 3D from the computer it runs on." if works(card) else "The graphics card of a virtual machine. It shows a picture but has no 3D."
        elif not card["driver"]:
            entry["state"] = "missing"
            entry["text"] = "No driver was found for this card. The picture is drawn by the processor."
        elif slowed(card):
            entry["state"] = "basic"
            entry["text"] = "NVIDIA has ended its support for this card. The built-in driver shows the desktop well, but games run slowly."
        elif not works(card):
            entry["state"] = "basic" if not machine["cpu"]["virtual"] else "good"
            entry["text"] = "This card shows a picture but can't draw in 3D."
        else:
            entry["text"] = "The built-in driver is the best one for this card."
        result.append(entry)
    for d in machine["others"]:
        group, wireless = d["class"] >> 8, d["class"] == 0x0280
        if d["driver"] and not (wireless and d["vendor"] == BROADCOM and d["device"] in WL_ONLY and d["driver"] != "wl"):
            if wireless:
                result.append({"id": d["slot"], "kind": "wifi", "name": d["name"], "driver": d["driver"], "state": "good", "text": "The built-in driver is the best one for this device.", "offer": None})
            continue
        if group not in (0x02, 0x04) or d["class"] in (0x0480,):
            continue
        kind = "wifi" if wireless else "network" if group == 0x02 else "sound"
        offer = "broadcom" if d["vendor"] == BROADCOM and d["device"] in WL_ONLY else None
        result.append({"id": d["slot"], "kind": kind, "name": d["name"] or f"Device {d['vendor']:04x}:{d['device']:04x}", "driver": d["driver"], "state": "missing", "offer": offer,
                       "text": "This Wi-Fi chip needs Broadcom's driver. Connect a network cable or a phone over USB to install it." if offer else "MaxOS has no driver for this device yet."})
    return result


def limits(machine, wish="auto"):
    """What people should know about games on this computer, most important first."""
    said = []
    card = game_card(machine, wish)
    how = direct3d(card)
    if card is None:
        return ["There is no graphics card that MaxOS can use for 3D. Only simple games will run."]
    if slowed(card):
        said.append("Games run slowly with the built-in driver." + (" Install NVIDIA's driver to use the full speed of this card." if nvidia_series(card["device"]) else ""))
    if how["11"] == "opengl":
        said.append("This graphics chip is too old for Vulkan. Older Windows games run, new ones don't.")
    elif how["12"] != "vkd3d-proton":
        said.append("Games that need DirectX 12 won't run on this graphics chip.")
    if not machine["cpu"]["avx"]:
        said.append("This processor has no AVX. Some games from 2018 and later refuse to start without it.")
    if machine["memory"] < 7600:
        said.append("New games often need 8 GB of memory or more." if machine["memory"] >= 3900 else "With this much memory, choose older or smaller games and close other apps before you play.")
    return said


def games(machine, wish="auto"):
    card = game_card(machine, wish)
    return {
        "card": card["slot"] if card else "",
        "card_name": card["name"] if card else "",
        "direct3d": direct3d(card),
        "environment": environment(machine, wish),
        "limits": limits(machine, wish),
        "cards": [{"slot": c["slot"], "name": c["name"], "dedicated": dedicated(c)} for c in machine["cards"] if works(c)],
    }
