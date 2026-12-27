#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthesizes the MaxOS sounds: sounds.py OUTPUT_FOLDER
Needs oggenc. Original work, CC-BY-SA 4.0."""
import os
import subprocess
import sys
import wave

import numpy as np

RATE = 48000
out = sys.argv[1]
rng = np.random.default_rng(4)


def tone(freq, length, attack=0.006, decay=5.0, partials=((1, 1), (2, .32), (3, .12), (4.02, .06)), detune=0.0):
    """A soft glass bell"""
    t = np.arange(int(length * RATE)) / RATE
    wave_ = sum(a * np.sin(2 * np.pi * freq * n * t * (1 + detune)) * np.exp(-t * decay * (0.6 + 0.4 * n)) for n, a in partials)
    return wave_ * np.minimum(t / attack, 1) * np.minimum((length - t) / 0.03, 1).clip(0)


def place(total, *parts):
    """parts: (start, signal, loudness, position from -1 left to 1 right)"""
    mix = np.zeros((int(total * RATE), 2))
    for start, signal, gain, pan in parts:
        i = int(start * RATE)
        n = min(len(signal), len(mix) - i)
        mix[i:i + n, 0] += signal[:n] * gain * np.sqrt((1 - pan) / 2)
        mix[i:i + n, 1] += signal[:n] * gain * np.sqrt((1 + pan) / 2)
    return mix


def room(mix, amount=0.22, length=0.9):
    """A short, dark echo so nothing sounds dry"""
    n = int(length * RATE)
    t = np.arange(n) / RATE
    tail = np.zeros((len(mix) + n, 2))
    tail[:len(mix)] = mix
    for channel in range(2):
        noise = rng.standard_normal(n) * np.exp(-t * 6.5)
        noise = np.convolve(noise, np.ones(24) / 24, "same")
        size = len(mix) + n
        wet = np.fft.irfft(np.fft.rfft(mix[:, channel], size) * np.fft.rfft(noise, size), size)
        tail[:, channel] += wet / max(np.abs(wet).max(), 1e-9) * np.abs(mix).max() * amount
    fade = int(0.05 * RATE)
    tail[-fade:] *= np.linspace(1, 0, fade)[:, None]
    return tail


def noise(length, low, high, curve):
    n = int(length * RATE)
    spectrum = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / RATE)
    spectrum[(f < low) | (f > high)] = 0
    s = np.fft.irfft(spectrum, n)
    return s / np.abs(s).max() * curve(np.linspace(0, 1, n))


def save(names, mix, level=0.5):
    mix = mix / np.abs(mix).max() * level
    first, *others = names.split()
    path = f"{out}/stereo/{first}.wav"
    with wave.open(path, "wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((mix * 32767).astype("<i2").tobytes())
    subprocess.run(["oggenc", "-Q", "-q", "4", "-o", f"{out}/stereo/{first}.oga", path], check=True)
    os.remove(path)
    for other in others:
        link = f"{out}/stereo/{other}.oga"
        if not os.path.lexists(link):
            os.symlink(first + ".oga", link)


def note(n):  # half tones from A4
    return 440 * 2 ** (n / 12)


os.makedirs(f"{out}/stereo", exist_ok=True)
with open(f"{out}/index.theme", "w") as f:
    f.write("[Sound Theme]\nName=MaxOS\nComment=MaxOS sounds\nInherits=freedesktop\nDirectories=stereo\n\n[stereo]\nOutputProfile=stereo\n")

pad = lambda n, l, d=1.2: tone(note(n), l, 0.35, d, ((1, 1), (2, .18), (3, .05)))
save("desktop-login service-login system-ready", room(place(3.2, (0, pad(-17, 3.2), .8, 0), (.05, pad(-10, 3.1), .6, -.4), (.12, pad(-5, 3), .5, .4),
     (.18, tone(note(2), 2.6, .01, 2.2), .45, -.2), (.36, tone(note(7), 2.4, .01, 2.2), .42, .25), (.56, tone(note(14), 2.2, .01, 2.2), .36, 0)), .35), .42)
save("desktop-logout service-logout", room(place(1.6, (0, tone(note(14), 1.4, .01, 3), .4, .2), (.16, tone(note(7), 1.4, .01, 3), .4, -.2), (.34, tone(note(2), 1.2, .01, 2.6), .45, 0)), .3), .36)
save("message message-new-instant message-new-email notification dialog-information", room(place(.9, (0, tone(note(10), .8, .004, 6), .6, -.15), (.09, tone(note(17), .8, .004, 6), .5, .15))), .42)
save("dialog-warning battery-caution window-attention", room(place(.9, (0, tone(note(5), .7, .004, 6), .6, 0), (.13, tone(note(5), .7, .004, 6), .6, 0))), .45)
save("dialog-error battery-low suspend-error", room(place(.9, (0, tone(note(-2), .7, .004, 6), .7, 0), (.12, tone(note(-7), .8, .004, 5), .7, 0))), .5)
save("dialog-question", room(place(.9, (0, tone(note(5), .6, .004, 7), .6, 0), (.1, tone(note(12), .8, .004, 6), .5, 0))), .42)
save("bell bell-terminal", room(place(.5, (0, tone(note(8), .4, .003, 11), .6, 0)), .15, .4), .36)
save("audio-volume-change", place(.12, (0, tone(note(12), .11, .002, 34, ((1, 1), (2, .2))), .6, 0)), .28)
save("device-added", room(place(.8, (0, tone(note(0), .5, .004, 8), .6, -.2), (.09, tone(note(7), .7, .004, 7), .55, .2))), .42)
save("device-removed", room(place(.8, (0, tone(note(7), .5, .004, 8), .55, .2), (.09, tone(note(0), .7, .004, 7), .6, -.2))), .42)
save("complete complete-download", room(place(1.2, (0, tone(note(5), .9, .004, 5), .5, -.2), (.08, tone(note(9), .9, .004, 5), .5, 0), (.16, tone(note(12), 1, .004, 4.500), .5, .2))), .42)
save("trash-empty", room(place(.6, (0, noise(.42, 500, 5200, lambda x: np.sin(np.pi * x ** .6) ** 2 * (1 - x)), .7, 0)), .2, .4), .34)
save("screen-capture camera-shutter", room(place(.4, (0, noise(.03, 1500, 9000, lambda x: (1 - x) ** 3), .9, 0), (.075, noise(.05, 900, 7000, lambda x: (1 - x) ** 3), .7, 0)), .12, .3), .4)
save("power-plug", room(place(.7, (0, tone(note(3), .6, .004, 7), .6, 0), (.07, tone(note(10), .6, .004, 7), .5, 0))), .4)
save("power-unplug", room(place(.7, (0, tone(note(10), .6, .004, 7), .5, 0), (.07, tone(note(3), .6, .004, 7), .6, 0))), .4)
save("alarm-clock-elapsed phone-incoming-call", room(place(2.4, *[(i * .6 + j * .1, tone(note(n), .5, .004, 7), .5, 0) for i in range(4) for j, n in enumerate((5, 9, 12))]), .25), .55)
