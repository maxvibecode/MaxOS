#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fills the English plural forms: "%n minute(s)" becomes "%n minute" and "%n minutes".

plurals.py FILE.ts, after lupdate -pluralonly made it."""
import re
import sys
import xml.etree.ElementTree as ET

tree = ET.parse(sys.argv[1])
for message in tree.getroot().iter("message"):
    source = message.find("source").text
    translation = message.find("translation")
    translation.attrib.pop("type", None)
    for child in list(translation):
        translation.remove(child)
    for form in (re.sub(r"\((s|es)\)", "", source), re.sub(r"\((s|es)\)", r"\1", source)):
        ET.SubElement(translation, "numerusform").text = form
tree.write(sys.argv[1], encoding="utf-8", xml_declaration=True)
