#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Turns Unicode's emoji-test.txt (package unicode-data) into the short list for
the emoji panel: group, emoji and name. Skin tones are left out."""
import re, sys

groups = ["Smileys & Emotion", "People & Body", "Animals & Nature", "Food & Drink", "Travel & Places",
          "Activities", "Objects", "Symbols", "Flags"]
group = None
for line in open(sys.argv[1], encoding="utf-8"):
    if line.startswith("# group: "):
        name = line[9:].strip()
        group = groups.index(name) if name in groups else None
    m = re.match(r"^([0-9A-F ]+?)\s*; fully-qualified\s*# (\S+) E[\d.]+ (.+)$", line)
    if m and group is not None and not re.search(r"1F3F[B-F]", m[1]):
        print(group, m[2], m[3].lower(), sep="\t")
