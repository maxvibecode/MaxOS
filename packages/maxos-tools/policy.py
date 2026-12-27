#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Writes the polkit policy for /usr/lib/maxos/admin and app-admin: one action per command,
so that each question says what it is about."""
MESSAGES = {
    "user-name": "Enter an administrator's password to change this name", "user-picture": "Enter an administrator's password to change this picture",
    "user-password": "Enter an administrator's password to set a new password", "user-add": "Enter an administrator's password to add a person",
    "user-remove": "Enter an administrator's password to remove a person", "user-admin": "Enter an administrator's password to change who is an administrator",
    "autologin": "Enter an administrator's password to change how this computer signs in", "locale": "Enter an administrator's password to add a language",
    "keyboard": "Enter an administrator's password to change the keyboard of the sign-in screen", "refresh": "Enter an administrator's password to look for updates",
    "update": "Enter an administrator's password to install updates", "update-again": "Enter an administrator's password to install updates", "update-set": "Enter an administrator's password to change how MaxOS updates itself",
    "update-undo": "Enter an administrator's password to go back to the version before the last update",
    "restore-create": "Enter an administrator's password to make a restore point", "restore-to": "Enter an administrator's password to go back to an earlier state",
    "restore-delete": "Enter an administrator's password to delete a restore point", "firewall": "Enter an administrator's password to change the firewall",
    "sharing": "Enter an administrator's password to change which folders others in the network can open",
    "remote-terminal": "Enter an administrator's password to change who can sign in to this computer from another one",
    "cleanup": "Enter an administrator's password to free disk space",
}
APPS = {"install": "install this app", "install-file": "install an app from a file", "remove": "remove this app", "update": "update this app", "refresh": "load the list of apps"}
print('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE policyconfig PUBLIC "-//freedesktop//DTD PolicyKit Policy Configuration 1.0//EN"\n'
      ' "http://www.freedesktop.org/standards/PolicyKit/1/policyconfig.dtd">\n<policyconfig>\n  <vendor>MaxOS</vendor>\n  <icon_name>org.maxos.Settings</icon_name>')
for name, message in {"own-password": "Change your own password", **MESSAGES}.items():
    # The tool checks the old password itself before it changes the caller's own one
    active = "yes" if name == "own-password" else "auth_admin_keep"
    print(f'''  <action id="org.maxos.admin.{name}">
    <description>{message}</description>
    <message>{message}</message>
    <defaults><allow_any>auth_admin</allow_any><allow_inactive>auth_admin</allow_inactive><allow_active>{active}</allow_active></defaults>
    <annotate key="org.freedesktop.policykit.exec.path">/usr/lib/maxos/admin</annotate>
    <annotate key="org.freedesktop.policykit.exec.argv1">{name}</annotate>
  </action>''')
for name, message in APPS.items():
    print(f'''  <action id="org.maxos.app.{name}">
    <description>Enter an administrator's password to {message}</description>
    <message>Enter an administrator's password to {message}</message>
    <defaults><allow_any>auth_admin</allow_any><allow_inactive>auth_admin</allow_inactive><allow_active>auth_admin_keep</allow_active></defaults>
    <annotate key="org.freedesktop.policykit.exec.path">/usr/lib/maxos/app-admin</annotate>
    <annotate key="org.freedesktop.policykit.exec.argv1">{name}</annotate>
  </action>''')
print("</policyconfig>")
