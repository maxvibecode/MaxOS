#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Writes the MaxOS icon themes: icons.py OUTPUT_FOLDER"""
import os
import sys

import icons_app as app
import icons_ui as ui

out = sys.argv[1]


def write(path, content):
    path = os.path.join(out, path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def alias(folder, name, others):
    for other in others.split():
        path = os.path.join(out, folder, other + ".svg")
        if not os.path.lexists(path):
            os.symlink(name + ".svg", path)


KINDS = ["apps", "places", "mimetypes", "devices", "status", "actions", "categories"]


def index(name, comment, inherits):
    dirs = [f"scalable/{k}" for k in KINDS]
    text = f"[Icon Theme]\nName={name}\nComment={comment}\nInherits={inherits}\nExample=folder\nDirectories={','.join(dirs)}\n"
    contexts = {"apps": "Applications", "places": "Places", "mimetypes": "MimeTypes", "devices": "Devices",
                "status": "Status", "actions": "Actions", "categories": "Categories"}
    for k in KINDS:
        size = 24 if k == "actions" else 64
        text += f"\n[scalable/{k}]\nSize={size}\nMinSize=12\nMaxSize=512\nType=Scalable\nContext={contexts[k]}\n"
    return text


write("MaxOS/index.theme", index("MaxOS", "MaxOS icons", "Adwaita,hicolor"))
write("MaxOS-Light/index.theme", index("MaxOS Light", "MaxOS icons for light windows", "MaxOS,Adwaita,hicolor"))

for name in ui.ICONS:
    write(f"MaxOS/ui/{name}.svg", ui.svg(name))
for theme, color in (("MaxOS", "#e6eaf6"), ("MaxOS-Light", "#2b3145")):
    for name, others in ui.ACTIONS.items():
        first, *rest = others.split()
        write(f"{theme}/scalable/actions/{first}.svg", ui.svg(name, color, 1.6))
        alias(f"{theme}/scalable/actions", first, " ".join(rest))

for name in app.APPS:
    write(f"MaxOS/scalable/apps/{name}.svg", app.app(name))
for name, others in app.APP_ALIASES.items():
    alias("MaxOS/scalable/apps", name, others)
write("MaxOS/scalable/apps/maxos.svg", app.logo())
alias("MaxOS/scalable/apps", "maxos", "start-here distributor-logo distributor-logo-maxos")

for name, symbol in app.FOLDERS.items():
    write(f"MaxOS/scalable/places/{name}.svg", app.folder(symbol))
write("MaxOS/scalable/places/folder-open.svg", app.folder(open_=True))
alias("MaxOS/scalable/places", "folder-open", "folder-visiting folder-drag-accept")
for name, others in app.FOLDER_ALIASES.items():
    alias("MaxOS/scalable/places", name, others)
write("MaxOS/scalable/places/user-trash.svg", app.trash(False))
write("MaxOS/scalable/places/user-trash-full.svg", app.trash(True))
alias("MaxOS/scalable/places", "user-trash", "trash-empty")
alias("MaxOS/scalable/places", "user-trash-full", "trash-full")

for name, (color, symbol, letters, others) in app.TYPES.items():
    write(f"MaxOS/scalable/mimetypes/{name}.svg", app.sheet(color, symbol, letters))
    alias("MaxOS/scalable/mimetypes", name, others)
for name, (body, others) in app.DEVICES.items():
    write(f"MaxOS/scalable/devices/{name}.svg", app.device(body))
    alias("MaxOS/scalable/devices", name, others)
for name, body in app.SIGNS.items():
    write(f"MaxOS/scalable/status/{name}.svg", body)
for name, others in app.SIGN_ALIASES.items():
    alias("MaxOS/scalable/status", name, others)
