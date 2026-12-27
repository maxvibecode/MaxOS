#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Asks MaxOS what it would do on many different computers: old and new processors, all
makers of graphics, one or two cards, little and much memory, BIOS and UEFI.

The computers are made up from what real drivers report. This proves the decisions, not
that a certain card works: that needs the card."""
import os
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, "../files"))
sys.dont_write_bytecode = True
import maxos_machine as m  # noqa: E402

CHOOSE = os.environ.get("CHOOSE_PROFILE") or os.path.join(here, "../../maxos-session/files/choose-profile")
if not os.path.exists(CHOOSE):
    CHOOSE = "/usr/lib/maxos/choose-profile"
HD, WQHD, UHD, SMALL = 1920 * 1080, 2560 * 1440, 3840 * 2160, 1366 * 768

# What the desktop does. memory MB, threads, OpenGL ES, renderer, million points/s, pixels
PROFILES = [
    ("no graphics card, 4 GB", 4096, 4, "", "", 0, HD, "lite"),
    ("virtual machine without 3D", 4096, 4, "3.2", "llvmpipe (LLVM 19.1.7, 256 bits)", 0, HD, "lite"),
    ("virtual machine with 3D", 8192, 4, "3.2", "virgl (Mesa Intel(R) UHD Graphics 630)", 1400, HD, "balanced"),
    ("netbook of 2008, 2 GB", 2048, 2, "2.0", "i915 (chipset: 945GME)", 40, 1024 * 600, "lite"),
    ("office PC of 2009, 4 GB", 4096, 2, "2.0", "Mesa Intel(R) G41 (ELK)", 170, 1680 * 1050, "lite"),
    ("laptop of 2012, 4 GB", 4096, 4, "3.0", "Mesa Intel(R) HD Graphics 4000 (IVB GT2)", 560, SMALL, "balanced"),
    ("laptop of 2012, 3 GB", 3072, 4, "3.0", "Mesa Intel(R) HD Graphics 4000 (IVB GT2)", 560, SMALL, "lite"),
    ("office laptop of 2018", 8192, 8, "3.2", "Mesa Intel(R) UHD Graphics 620 (KBL GT2)", 1500, HD, "balanced"),
    ("thin laptop of 2023", 16384, 16, "3.2", "Mesa Intel(R) Graphics (RPL-P)", 5200, HD, "full"),
    ("the same with a 4K screen", 16384, 16, "3.2", "Mesa Intel(R) Graphics (RPL-P)", 5200, UHD, "balanced"),
    ("laptop with AMD graphics", 16384, 12, "3.2", "AMD Radeon 680M (radeonsi, rembrandt, ACO)", 7000, HD, "full"),
    ("PC with a GeForce 8400 GS", 4096, 4, "3.0", "NV98", 330, HD, "balanced"),
    ("PC with a GeForce GT 1030, free driver", 8192, 4, "3.2", "NV138", 900, HD, "balanced"),
    ("PC with a GeForce GTX 1060", 16384, 8, "3.2", "NVIDIA GeForce GTX 1060 6GB/PCIe/SSE2", 16000, WQHD, "full"),
    ("PC with a Radeon HD 5450", 4096, 2, "3.1", "AMD CEDAR (DRM 2.51.0)", 480, HD, "balanced"),
    ("PC with a Radeon RX 580", 16384, 12, "3.2", "AMD Radeon RX 580 Series (radeonsi, polaris10)", 17000, HD, "full"),
    ("PC with an Arc A380", 16384, 12, "3.2", "Mesa Intel(R) Arc(tm) A380 Graphics (DG2)", 12000, HD, "full"),
    ("strong PC with two 4K screens", 65536, 32, "3.2", "AMD Radeon RX 9070 XT (radeonsi, navi48)", 60000, 2 * UHD, "full"),
    ("strong card, processor with two threads", 8192, 2, "3.2", "AMD Radeon RX 6600 (radeonsi, navi23)", 24000, HD, "balanced"),
    ("strong card, 2 GB of memory", 2048, 4, "3.2", "AMD Radeon RX 6600 (radeonsi, navi23)", 24000, HD, "lite"),
    ("a card nobody knows yet", 32768, 16, "3.2", "Something New 9000", 50000, UHD, "full"),
    ("a card that could not be measured", 8192, 8, "3.2", "Something Odd", 0, HD, "balanced"),
]

ALL = {"dxvk": True, "dxvk1": True, "vkd3d": True}
NO12 = {"dxvk": True, "dxvk1": True, "vkd3d": False}
OLD = {"dxvk": False, "dxvk1": True, "vkd3d": False}
FEW = {"dxvk": False, "dxvk1": False, "vkd3d": False}


def card(vendor, device, driver, memory=0, can=None, kind="discrete", slot="0000:01:00.0", boot=True, name="card", gl=False):
    return {"gl": gl, "slot": slot, "vendor": vendor, "device": device, "name": name, "driver": driver, "boot": boot, "memory": memory, "screens": int(boot), "vulkan": None if can is None else {"type": kind, "memory": memory, **can}}


def inside(vendor, device, driver, memory=2048, can=None, boot=True):
    return card(vendor, device, driver, memory, can, "integrated", "0000:00:02.0", boot, "built in")


def computer(*cards, memory=16384, level=3, firmware="uefi", secure=True, virtual=False, others=(), laptop=False):
    return {"cpu": {"name": "processor", "threads": 8, "cores": 4, "level": level, "avx": level >= 3, "virtual": virtual}, "memory": memory, "firmware": firmware, "secure_boot": secure and firmware == "uefi",
            "laptop": laptop, "cards": list(cards), "others": list(others), "profile": "balanced", "renderer": "", "speed": 0, "live": False}


WIFI = {"slot": "0000:03:00.0", "class": 0x0280, "vendor": 0x14E4, "device": 0x4360, "name": "BCM4360", "driver": ""}
INTEL_WIFI = {"slot": "0000:03:00.0", "class": 0x0280, "vendor": 0x8086, "device": 0x2725, "name": "Wi-Fi 6E", "driver": "iwlwifi"}
OFFLOAD = {"__NV_PRIME_RENDER_OFFLOAD": "1", "__VK_LAYER_NV_optimus": "NVIDIA_only", "__GLX_VENDOR_LIBRARY_NAME": "nvidia"}

# computer, card for games, Direct3D 8-11, Direct3D 12, environment, state of the drivers, offers, words in the limits
GAMES = [
    ("AMD card, new", computer(card(m.AMD, 0x7480, "amdgpu", 8192, ALL)), "0000:01:00.0", "dxvk", "vkd3d-proton", {}, ["good"], [], []),
    ("AMD card, old BIOS computer", computer(card(m.AMD, 0x6798, "amdgpu", 3072, NO12), firmware="bios", level=1, memory=4096), "0000:01:00.0", "dxvk", "none", {}, ["good"], [], ["DirectX 12", "AVX", "8 GB"]),
    ("Radeon HD 5450: OpenGL only", computer(card(m.AMD, 0x68F9, "radeon", 512), firmware="bios", level=1, memory=2048), "0000:01:00.0", "opengl", "none", {}, ["good"], [], ["too old for Vulkan", "AVX", "older or smaller games"]),
    ("Intel, new", computer(inside(m.INTEL, 0xA7A0, "i915", 4096, ALL)), "0000:00:02.0", "dxvk", "vkd3d-proton", {}, ["good"], [], []),
    ("Intel of 2013", computer(inside(m.INTEL, 0x0412, "i915", 1536, OLD), memory=8192, firmware="bios"), "0000:00:02.0", "dxvk1", "none", {}, ["good"], [], ["DirectX 12"]),
    ("Intel of 2010", computer(inside(m.INTEL, 0x0046, "i915"), memory=4096, level=2, firmware="bios"), "0000:00:02.0", "opengl", "none", {}, ["good"], [], ["too old for Vulkan", "AVX", "8 GB"]),
    ("Intel Arc card", computer(card(m.INTEL, 0xE20B, "xe", 12288, ALL)), "0000:01:00.0", "dxvk", "vkd3d-proton", {}, ["good"], [], []),
    ("GeForce RTX, free driver", computer(card(m.NVIDIA, 0x2684, "nouveau", 24576, ALL)), "0000:01:00.0", "dxvk", "vkd3d-proton", {}, ["better"], ["nvidia-current"], []),
    ("GeForce RTX, NVIDIA's driver", computer(card(m.NVIDIA, 0x2684, "nvidia", 24576, ALL)), "0000:01:00.0", "dxvk", "vkd3d-proton", {}, ["good"], [], []),
    ("GeForce GTX 1080, free driver", computer(card(m.NVIDIA, 0x1B80, "nouveau", 8192, ALL)), "0000:01:00.0", "dxvk", "vkd3d-proton", {}, ["better"], ["nvidia-580"], ["Install NVIDIA's driver"]),
    ("GeForce GTX 660: no driver from NVIDIA", computer(card(m.NVIDIA, 0x11C0, "nouveau", 2048, OLD), firmware="bios"), "0000:01:00.0", "dxvk1", "none", {}, ["basic"], [], ["slowly", "DirectX 12"]),
    ("GeForce card without any driver", computer(card(m.NVIDIA, 0x2F04, "", 0)), "", "opengl", "none", {}, ["missing"], ["nvidia-current"], ["no graphics card"]),
    ("laptop: Intel and GeForce RTX, free driver", computer(inside(m.INTEL, 0xA7A0, "i915", 4096, ALL), card(m.NVIDIA, 0x28A0, "nouveau", 8192, ALL, boot=False), laptop=True), "0000:01:00.0", "dxvk", "vkd3d-proton", {"DRI_PRIME": "pci-0000_01_00_0!"}, ["good", "better"], ["nvidia-current"], []),
    ("laptop: Intel and GeForce RTX, NVIDIA's driver", computer(inside(m.INTEL, 0xA7A0, "i915", 4096, ALL), card(m.NVIDIA, 0x28A0, "nvidia", 8192, ALL, boot=False), laptop=True), "0000:01:00.0", "dxvk", "vkd3d-proton", OFFLOAD, ["good", "good"], [], []),
    ("laptop: Intel and GeForce MX150, free driver", computer(inside(m.INTEL, 0x5917, "i915", 4096, ALL), card(m.NVIDIA, 0x1D10, "nouveau", 2048, ALL, boot=False), laptop=True), "0000:00:02.0", "dxvk", "vkd3d-proton", {}, ["good", "better"], ["nvidia-580"], []),
    ("laptop: Intel and GeForce MX150, NVIDIA's driver", computer(inside(m.INTEL, 0x5917, "i915", 4096, ALL), card(m.NVIDIA, 0x1D10, "nvidia", 2048, ALL, boot=False), laptop=True), "0000:01:00.0", "dxvk", "vkd3d-proton", OFFLOAD, ["good", "good"], [], []),
    ("laptop: AMD built in and AMD card", computer(inside(m.AMD, 0x1681, "amdgpu", 512, ALL), card(m.AMD, 0x73FF, "amdgpu", 8192, ALL, boot=False), laptop=True), "0000:01:00.0", "dxvk", "vkd3d-proton", {"DRI_PRIME": "pci-0000_01_00_0!"}, ["good", "good"], [], []),
    ("PC: screen on the card, graphics built in too", computer(inside(m.INTEL, 0x4680, "i915", 4096, ALL, boot=False), card(m.AMD, 0x744C, "amdgpu", 20480, ALL)), "0000:01:00.0", "dxvk", "vkd3d-proton", {}, ["good", "good"], [], []),
    ("PC: old card beside newer graphics built in", computer(inside(m.INTEL, 0x3E92, "i915", 4096, ALL, boot=False), card(m.AMD, 0x6779, "radeon", 1024)), "0000:00:02.0", "dxvk", "vkd3d-proton", {"DRI_PRIME": "pci-0000_00_02_0!"}, ["good", "good"], [], []),
    ("PC: card handed to a virtual machine", computer(inside(m.INTEL, 0x4680, "i915", 4096, ALL), card(m.NVIDIA, 0x2684, "vfio-pci", 24576, None, boot=False)), "0000:00:02.0", "dxvk", "vkd3d-proton", {}, ["good", "good"], [], []),
    ("server graphics", computer(card(0x1A03, 0x2000, "ast"), memory=32768), "", "opengl", "none", {}, ["basic"], [], ["no graphics card"]),
    ("virtual machine without 3D", computer(card(0x1234, 0x1111, "bochs-drm"), virtual=True, memory=4096), "", "opengl", "none", {}, ["good"], [], ["no graphics card"]),
    ("virtual machine, Virtio without 3D", computer(card(0x1AF4, 0x1050, "virtio-pci"), virtual=True, memory=4096), "", "opengl", "none", {}, ["good"], [], ["no graphics card"]),
    ("virtual machine, Virtio with 3D", computer(card(0x1AF4, 0x1050, "virtio-pci", gl=True), virtual=True), "0000:01:00.0", "opengl", "none", {}, ["good"], [], ["too old for Vulkan"]),
    ("virtual machine, VMware without 3D", computer(card(0x15AD, 0x0405, "vmwgfx"), virtual=True), "", "opengl", "none", {}, ["good"], [], ["no graphics card"]),
    ("a maker nobody knows yet", computer(card(0x1ED5, 0x0222, "newgpu", 16384, ALL)), "0000:01:00.0", "dxvk", "vkd3d-proton", {}, ["good"], [], []),
    ("Wi-Fi from Broadcom without driver", computer(inside(m.INTEL, 0x0A2E, "i915", 1536, OLD), others=[WIFI], memory=8192, laptop=True), "0000:00:02.0", "dxvk1", "none", {}, ["good", "missing"], ["broadcom"], ["DirectX 12"]),
    ("Wi-Fi from Intel", computer(inside(m.INTEL, 0xA7A0, "i915", 4096, ALL), others=[INTEL_WIFI]), "0000:00:02.0", "dxvk", "vkd3d-proton", {}, ["good", "good"], [], []),
]
LEVELS = [
    ("Core 2 Duo of 2006", "sse sse2 ssse3 cx16 lahf_lm", 1),
    ("Core i5 of 2010", "ssse3 cx16 lahf_lm popcnt sse4_1 sse4_2", 2),
    ("Core i5 of 2012", "ssse3 cx16 lahf_lm popcnt sse4_1 sse4_2 avx f16c", 2),
    ("Ryzen of 2017", "ssse3 cx16 lahf_lm popcnt sse4_1 sse4_2 avx avx2 bmi1 bmi2 f16c fma abm movbe", 3),
    ("Ryzen of 2022", "ssse3 cx16 lahf_lm popcnt sse4_1 sse4_2 avx avx2 bmi1 bmi2 f16c fma abm movbe avx512f avx512bw avx512cd avx512dq avx512vl", 4),
    ("AVX-512 without AVX2 does not count", "ssse3 cx16 lahf_lm popcnt sse4_1 sse4_2 avx512f avx512bw avx512cd avx512dq avx512vl", 2),
]
SERIES = [(0x2F04, "current"), (0x1F82, "current"), (0x1E02, "current"), (0x1D81, "580"), (0x1B80, "580"), (0x13C2, "580"), (0x1380, "580"), (0x1187, None), (0x0DE1, None), (0x0611, None)]

wrong = 0


def check(what, got, wanted):
    global wrong
    if got != wanted:
        wrong += 1
        print(f"WRONG  {what}: {got!r} instead of {wanted!r}")


for name, memory, threads, version, renderer, speed, pixels, wanted in PROFILES:
    check(name, subprocess.run(["sh", CHOOSE, *map(str, (memory, threads, version, renderer, speed, pixels))], capture_output=True, text=True).stdout.strip(), wanted)
for name, machine, slot, eleven, twelve, env, states, offers, words in GAMES:
    got = m.games(machine)
    check(name + ", card", got["card"], slot)
    check(name + ", Direct3D 8-11", got["direct3d"]["11"], eleven)
    check(name + ", Direct3D 12", got["direct3d"]["12"], twelve)
    check(name + ", environment", got["environment"], env)
    found = m.drivers(machine)
    check(name + ", drivers", [d["state"] for d in found], states)
    check(name + ", offers", [d["offer"] for d in found if d["offer"]], offers)
    check(name + ", number of remarks", len(got["limits"]), len(words))
    for word, line in zip(words, got["limits"]):
        check(f"{name}, remark about {word}", word in line, True)
for name, flags, wanted in LEVELS:
    check(name, m.level(flags.split()), wanted)
for device, wanted in SERIES:
    check(f"NVIDIA series of {device:04x}", m.nvidia_series(device), wanted)
# The card chosen in Settings counts, as long as it is there
two = next(g[1] for g in GAMES if g[0].startswith("laptop: Intel and GeForce RTX, free"))
check("chosen card", m.games(two, "0000:00:02.0")["environment"], {})
check("chosen card that is gone", m.games(two, "0000:09:00.0")["card"], "0000:01:00.0")
total = len(PROFILES) + len(GAMES) + len(LEVELS) + len(SERIES) + 2
print(f"{total} computers and questions, {wrong} wrong answers")
sys.exit(bool(wrong))
