# SPDX-License-Identifier: GPL-3.0-or-later
"""MaxOS app icons, folders, file types, devices and the logo.

Apps are glass tiles: a colored gradient, and a white symbol in two layers.
Original artwork for MaxOS, CC-BY-SA 4.0.
"""
from icons_ui import ICONS

# --- the logo: two overlapping glass peaks that make an M
LOGO_DEFS = '''<linearGradient id="la" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#8fd0ff"/><stop offset="1" stop-color="#5b7cff"/></linearGradient>
<linearGradient id="lb" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#d9a6ff"/><stop offset="1" stop-color="#8a5cff"/></linearGradient>
<linearGradient id="lc" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff" stop-opacity=".95"/><stop offset="1" stop-color="#ffffff" stop-opacity=".45"/></linearGradient>'''


def logo_shapes(left="url(#la)", right="url(#lb)", middle="url(#lc)"):
    return (f'<path d="M11.500 48L23.500 19.500 35.500 48z" fill="{left}" stroke="{left}" stroke-width="7" stroke-linejoin="round"/>'
            f'<path d="M28.500 48L40.500 19.500 52.500 48z" fill="{right}" stroke="{right}" stroke-width="7" stroke-linejoin="round" opacity=".92"/>'
            f'<path d="M32 39.800l3.200 7.700a2 2 0 01-1.900 2.900h-2.600a2 2 0 01-1.900-2.900z" fill="{middle}"/>')


def wrap(body, defs="", size=64):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}">'
            f"<defs>{defs}</defs>{body}</svg>\n")


def logo():
    return wrap(logo_shapes(), LOGO_DEFS)


def tile(top, bottom, symbol, extra=""):
    defs = (f'<linearGradient id="bg" x1=".15" y1="0" x2=".85" y2="1"><stop offset="0" stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/></linearGradient>'
            '<linearGradient id="hi" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".55"/><stop offset=".45" stop-color="#fff" stop-opacity=".06"/><stop offset="1" stop-color="#fff" stop-opacity=".16"/></linearGradient>'
            '<linearGradient id="gl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".20"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
            '<linearGradient id="w" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity=".86"/></linearGradient>') + extra
    shape = "M20 4h24c11 0 16 5 16 16v24c0 11-5 16-16 16H20C9 60 4 55 4 44V20C4 9 9 4 20 4z"
    inner = "M20 4.750h24c10.500 0 15.250 4.750 15.250 15.250v24c0 10.500-4.750 15.250-15.250 15.250H20C9.500 59.250 4.750 54.500 4.750 44V20C4.750 9.500 9.500 4.750 20 4.750z"
    return wrap(f'<path d="{shape}" fill="url(#bg)"/><path d="M20 4h24c11 0 16 5 16 16v9c-14 5-42 5-56 0v-9C4 9 9 4 20 4z" fill="url(#gl)"/>'
                f'<path d="{inner}" fill="none" stroke="url(#hi)" stroke-width="1.500"/>{symbol}', defs)


def line(name, width=1.75, scale=1.55, opacity=1):
    """A line icon in the middle of a tile."""
    offset = 32 - 12 * scale
    return (f'<g transform="translate({offset} {offset}) scale({scale})" fill="none" stroke="#fff" stroke-width="{width}" '
            f'stroke-linecap="round" stroke-linejoin="round" opacity="{opacity}">{ICONS[name].replace("currentColor", "#fff").lstrip("~")}</g>')


F, B = 'fill="url(#w)"', 'fill="#fff" opacity=".48"'
S = 'fill="none" stroke="#fff" stroke-linecap="round" stroke-linejoin="round"'

GEAR = ("M29.200 15.800a2.850 2.850 0 015.600 0l.5 2.300a2.850 2.850 0 004.300 1.800l2-1.300a2.850 2.850 0 013.900 3.900l-1.300 2a2.850 2.850 0 001.800 4.300l2.300.500"
        "a2.850 2.850 0 010 5.500l-2.300.500a2.850 2.850 0 00-1.800 4.300l1.300 2a2.850 2.850 0 01-3.900 3.900l-2-1.300a2.850 2.850 0 00-4.300 1.800l-.5 2.300a2.850 2.850 0 01-5.600 0"
        "l-.5-2.300a2.850 2.850 0 00-4.300-1.800l-2 1.300a2.850 2.850 0 01-3.900-3.900l1.300-2a2.850 2.850 0 00-1.800-4.300l-2.300-.5a2.850 2.850 0 010-5.500l2.300-.5"
        "a2.850 2.850 0 001.800-4.300l-1.300-2a2.850 2.850 0 013.900-3.900l2 1.300a2.850 2.850 0 004.300-1.800z")

APPS = {
    "org.maxos.Files": ("#6fb1ff", "#3f63e8", f'<path d="M15 24a4 4 0 014-4h8.200c1.100 0 2.100.4 2.900 1.200l2.300 2.300H45a4 4 0 014 4V38H15z" {B}/><path d="M15 30.500a3.500 3.500 0 013.500-3.500h27a3.500 3.500 0 013.500 3.500V41a4.500 4.500 0 01-4.500 4.500h-25A4.500 4.500 0 0115 41z" {F}/>'),
    "org.maxos.Terminal": ("#3b4260", "#161a29", f'<path d="M18 23l10 9-10 9" {S} stroke-width="5"/><path d="M33 42h13" {S} stroke-width="5" opacity=".55"/>'),
    "org.maxos.Settings": ("#8e9ab8", "#4a5676", f'<path d="{GEAR}" {F}/><circle cx="32" cy="31.500" r="6.300" fill="#66728f"/>'),
    "org.maxos.Store": ("#a98bff", "#6a3df0", f'<path d="M24.500 27v-3.500a7.500 7.500 0 0115 0V27" {S} stroke-width="3.600" opacity=".6"/><path d="M19.200 25.500h25.600a2 2 0 012 1.800l1.700 16.400a4.500 4.500 0 01-4.500 5H20a4.500 4.500 0 01-4.500-5l1.700-16.400a2 2 0 012-1.800z" {F}/><path d="M32 31v10M27.500 37l4.500 4.300 4.500-4.300" fill="none" stroke="#7a4df5" stroke-width="3.200" stroke-linecap="round" stroke-linejoin="round"/>'),
    "org.maxos.TaskManager": ("#4fd1c5", "#1d8f97", f'<rect x="14" y="17" width="36" height="30" rx="5" {B}/><path d="M17.500 34h6l4-10.500 6.500 18 4.500-11h8" {S} stroke-width="3.800"/>'),
    "org.maxos.Calculator": ("#ffb469", "#f0773a", f'<rect x="18" y="14" width="28" height="36" rx="5.500" {F}/><rect x="22.500" y="18.500" width="19" height="7.500" rx="2.200" fill="#f3854a"/><g fill="#f3854a"><rect x="22.500" y="30" width="5" height="5" rx="1.500"/><rect x="29.500" y="30" width="5" height="5" rx="1.500"/><rect x="36.500" y="30" width="5" height="5" rx="1.500"/><rect x="22.500" y="39" width="5" height="5" rx="1.500"/><rect x="29.500" y="39" width="5" height="5" rx="1.500"/><rect x="36.500" y="39" width="5" height="5" rx="1.500"/></g>'),
    "org.maxos.TextEditor": ("#ffd76a", "#f2a62f", f'<path d="M18 19a5 5 0 015-5h12.500L46 24.500V45a5 5 0 01-5 5H23a5 5 0 01-5-5z" {F}/><path d="M35.500 14v7.500a3 3 0 003 3H46z" fill="#e79a25" opacity=".55"/><path d="M24 30h16M24 36h16M24 42h9" fill="none" stroke="#e79a25" stroke-width="2.800" stroke-linecap="round"/>'),
    "org.maxos.Photos": ("#7fd8ff", "#2f8fe6", f'<circle cx="24" cy="23" r="4.500" {F}/><path d="M13 43.500l11-12.500a3 3 0 014.500 0L40 44.500z" {B}/><path d="M23 45.500l13.700-15a3 3 0 014.400 0l9.900 11v.5a4 4 0 01-4 4H24z" {F}/>'),
    "org.maxos.Video": ("#ff8f8f", "#e2466a", f'<rect x="13" y="18" width="38" height="28" rx="6" {B}/><path d="M27.500 25.200v13.600a1.500 1.500 0 002.300 1.300l10.700-6.800a1.500 1.500 0 000-2.500l-10.700-6.900a1.500 1.500 0 00-2.300 1.300z" {F}/>'),
    "org.maxos.Music": ("#ff9ad5", "#c94bb8", f'<path d="M26.500 42V22.500l19-4.500v19.500" {S} stroke-width="4"/><circle cx="21.700" cy="42.500" r="5.500" {F}/><circle cx="40.700" cy="38" r="5.500" {F}/>'),
    "org.maxos.Browser": ("#7fc8ff", "#4a6bf0", line("globe", 1.7, 1.65)),
    "org.maxos.Camera": ("#a8b4cc", "#58678a", f'<path d="M14 25.500a4.500 4.500 0 014.500-4.500h5l2.600-4a2.500 2.500 0 012-1.100h7.800a2.500 2.500 0 012 1.100l2.600 4h5a4.500 4.500 0 014.500 4.500V42a4.500 4.500 0 01-4.500 4.500h-27A4.500 4.500 0 0114 42z" {F}/><circle cx="32" cy="33" r="8.500" fill="#62718f"/><circle cx="32" cy="33" r="4.300" fill="#c9d4ea"/>'),
    "org.maxos.Screenshot": ("#7ee3b8", "#25a57b", line("screenshot", 2, 1.65)),
    "org.maxos.RemoteDesktop": ("#74c0fc", "#2f6fd0", f'<rect x="12.500" y="16" width="30" height="21" rx="4.500" {B}/><path d="M24 43.500h9" {S} stroke-width="3.500" opacity=".6"/><rect x="24" y="24.500" width="28" height="20" rx="4.500" {F}/><path d="M33 38.500l8-7.500M41.500 37v-6.500H35" fill="none" stroke="#3c7bd8" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'),
    "org.maxos.WindowsVM": ("#8ab6ff", "#5748d8", f'<rect x="13" y="15" width="38" height="28" rx="5" {B}/><rect x="18.500" y="21" width="27" height="17.500" rx="3" {F}/><path d="M18.500 26h27" stroke="#6470e4" stroke-width="2.200"/><path d="M22.500 23.500h.01M26 23.500h.01" stroke="#6470e4" stroke-width="2.300" stroke-linecap="round"/><path d="M24 49h16" {S} stroke-width="3.600"/>'),
    "org.maxos.WindowsApps": ("#86b7ff", "#4b57dd", line("windows-app", 1.8, 1.65)),
    "org.maxos.Disks": ("#9aa7c4", "#4d5a7c", f'<rect x="14" y="15" width="36" height="34" rx="6" {F}/><circle cx="32" cy="29.500" r="9" fill="#5e6b8c"/><circle cx="32" cy="29.500" r="2.800" fill="#e7ecf8"/><path d="M20 43.500h5" stroke="#5e6b8c" stroke-width="3" stroke-linecap="round"/>'),
    "org.maxos.Archive": ("#ffc27a", "#d9822b", f'<rect x="13.500" y="17" width="37" height="9.500" rx="3" {F}/><path d="M16.500 28.500h31V42a5 5 0 01-5 5h-21a5 5 0 01-5-5z" {B}/><path d="M27 34h10" {S} stroke-width="3.800"/>'),
    "org.maxos.Printers": ("#9fb4d8", "#52698f", line("printer", 1.8, 1.65)),
    "org.maxos.Installer": ("#8fb4ff", "#6a4cf0", f'<path d="M14 39v4a5 5 0 005 5h26a5 5 0 005-5v-4" {S} stroke-width="4.200" opacity=".6"/><path d="M32 15v22M22.500 28.500L32 38l9.500-9.500" {S} stroke-width="5"/>'),
    "org.maxos.Welcome": ("#ffa9c6", "#8d5cf6", f'<path d="M29 14.500l4.300 12.200L45.500 31l-12.200 4.300L29 47.500l-4.300-12.200L12.500 31l12.200-4.300z" {F}/><path d="M46 36.500l1.900 5.100 5.100 1.900-5.100 1.900L46 50.500l-1.900-5.100-5.100-1.900 5.100-1.900zM45 13l1.300 3.700L50 18l-3.700 1.300L45 23l-1.300-3.700L40 18l3.700-1.300z" {B}/>'),
    "org.maxos.Help": ("#8fd3f4", "#3f7fd6", line("help", 1.9, 1.7)),
    "org.maxos.UsbMaker": ("#8ee0c0", "#2f9b8f", f'<rect x="24" y="12.500" width="16" height="12" rx="2.500" {B}/><rect x="19" y="23" width="26" height="29" rx="5.500" {F}/><path d="M32 29.500v13M26.500 37.500l5.500 5.500 5.500-5.500" fill="none" stroke="#2f9b8f" stroke-width="3.400" stroke-linecap="round" stroke-linejoin="round"/>'),
    "org.maxos.Restore": ("#8fe3a2", "#2d9d6d", line("history", 1.9, 1.7)),
    "org.maxos.Update": ("#7ed0ff", "#3a78e0", line("update", 1.9, 1.7)),
    "org.maxos.Documents": ("#ff9d8a", "#dd4b4b", f'<path d="M18 19a5 5 0 015-5h12.500L46 24.500V45a5 5 0 01-5 5H23a5 5 0 01-5-5z" {F}/><path d="M35.500 14v7.500a3 3 0 003 3H46z" fill="#d84c4c" opacity=".5"/><path d="M24 31h16M24 37.500h16M24 44h10" fill="none" stroke="#d84c4c" stroke-width="2.800" stroke-linecap="round"/>'),
    "org.maxos.Office": ("#ff9f7a", "#e0582f", line("document", 1.9, 1.65)),
    "org.maxos.Mail": ("#86c5ff", "#3d6fe8", line("mail", 1.9, 1.65)),
    "org.maxos.Games": ("#b79bff", "#7440ea", line("gamepad", 1.9, 1.65)),
    "org.maxos.Chat": ("#8be8b0", "#26a269", line("chat", 1.9, 1.65)),
    "org.maxos.Development": ("#8b9bd4", "#3f4c86", line("code", 2.1, 1.65)),
    "org.maxos.System": ("#9aa7c4", "#4d5a7c", line("wrench", 1.9, 1.65)),
    "org.maxos.App": ("#a9b6d6", "#66749b", line("apps", 1.9, 1.6)),
    "org.maxos.Keyboard": ("#a8b4cc", "#58678a", line("keyboard", 1.8, 1.65)),
    "org.maxos.Firewall": ("#ffab8a", "#d9553f", line("shield-check", 1.9, 1.65)),
    "org.maxos.Backup": ("#8fe3a2", "#2d9d6d", line("cloud", 1.9, 1.65)),
}

# Icon names of programs MaxOS includes and of common categories
APP_ALIASES = {
    "org.maxos.Files": "system-file-manager org.gnome.Nautilus pcmanfm-qt nemo thunar file-manager",
    "org.maxos.Terminal": "utilities-terminal terminal foot qterminal xterm org.gnome.Terminal",
    "org.maxos.Settings": "preferences-system preferences-desktop systemsettings",
    "org.maxos.Store": "system-software-install org.gnome.Software software-center",
    "org.maxos.TaskManager": "utilities-system-monitor org.gnome.SystemMonitor htop",
    "org.maxos.Calculator": "accessories-calculator org.gnome.Calculator calc",
    "org.maxos.TextEditor": "accessories-text-editor featherpad org.gnome.TextEditor",
    "org.maxos.Photos": "multimedia-photo-viewer lximage-qt image-viewer eog",
    "org.maxos.Video": "multimedia-video-player applications-multimedia mpv io.mpv.Mpv",
    "org.maxos.Music": "multimedia-audio-player",
    "org.maxos.Browser": "web-browser internet-web-browser applications-internet",
    "org.maxos.Camera": "camera-app",
    "org.maxos.Screenshot": "applets-screenshooter accessories-screenshot",
    "org.maxos.RemoteDesktop": "preferences-desktop-remote-desktop krdc remmina org.remmina.Remmina",
    "org.maxos.Disks": "gnome-disks org.gnome.DiskUtility gparted disk-utility drive-multidisk",
    "org.maxos.Archive": "lxqt-archiver file-roller org.gnome.FileRoller ark utilities-file-archiver",
    "org.maxos.Printers": "preferences-devices-printer system-config-printer",
    "org.maxos.Documents": "accessories-document-viewer org.gnome.Evince okular qpdfview",
    "org.maxos.Update": "system-software-update software-update-available",
    "org.maxos.WindowsApps": "wine application-x-wine-extension winecfg wine-winecfg",
    "org.maxos.Office": "applications-office", "org.maxos.Mail": "internet-mail",
    "org.maxos.Games": "applications-games", "org.maxos.Chat": "internet-chat",
    "org.maxos.Development": "applications-development", "org.maxos.System": "applications-system applications-utilities applications-other",
    "org.maxos.App": "application-default-icon application-x-executable-app", "org.maxos.Help": "help-browser-app",
    "org.maxos.Keyboard": "preferences-desktop-keyboard", "org.maxos.Firewall": "preferences-system-firewall security-medium",
}


def app(name):
    top, bottom, symbol = APPS[name]
    return tile(top, bottom, symbol)


# --- folders and places
def folder(symbol=None, colors=("#6aa5ff", "#4a6cf0", "#9cc7ff", "#6f8dfa"), open_=False):
    defs = (f'<linearGradient id="b" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{colors[0]}"/><stop offset="1" stop-color="{colors[1]}"/></linearGradient>'
            f'<linearGradient id="f" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{colors[2]}"/><stop offset="1" stop-color="{colors[3]}"/></linearGradient>'
            '<linearGradient id="h" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".6"/><stop offset="1" stop-color="#fff" stop-opacity=".05"/></linearGradient>')
    body = '<path d="M5 17a6 6 0 016-6h12.700c1.500 0 3 .6 4.100 1.700l3.300 3.300H53a6 6 0 016 6v22H5z" fill="url(#b)"/>'
    if open_:
        body += ('<path d="M12 21h40a2.500 2.500 0 012.500 2.500V40h-45V23.500A2.500 2.500 0 0112 21z" fill="#f3f6ff"/>'
                 '<path d="M8.500 29.500h47a4 4 0 013.900 4.900l-3 13.900a6 6 0 01-5.900 4.700H12.500a6 6 0 01-5.900-4.700l-2-13.900a4 4 0 013.900-4.900z" fill="url(#f)"/>'
                 '<path d="M8.500 30.250h47a3.250 3.250 0 013.200 4" fill="none" stroke="url(#h)" stroke-width="1.500"/>')
    else:
        body += ('<path d="M5 27a5 5 0 015-5h44a5 5 0 015 5v20a6 6 0 01-6 6H11a6 6 0 01-6-6z" fill="url(#f)"/>'
                 '<path d="M5.750 27A4.250 4.250 0 0110 22.750h44A4.250 4.250 0 0158.250 27v20" fill="none" stroke="url(#h)" stroke-width="1.500"/>')
    if symbol:
        glyph = ICONS[symbol].lstrip("~").replace("currentColor", "#fff")
        body += (f'<g transform="translate(20.500 26) scale(.96)" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" '
                 f'stroke-linejoin="round" opacity=".92">{glyph}</g>')
    return wrap(body, defs)


FOLDERS = {
    "folder": None, "folder-documents": "document", "folder-download": "download", "folder-music": "music",
    "folder-pictures": "image", "folder-videos": "film", "folder-publicshare": "users", "folder-templates": "layout",
    "folder-remote": "globe", "user-home": "home", "user-desktop": "desktop", "folder-games": "gamepad",
    "folder-code": "code", "folder-locked": "lock", "folder-windows": "windows-app", "folder-cloud": "cloud",
    "folder-recent": "clock", "folder-favorites": "star",
}
FOLDER_ALIASES = {
    "folder": "inode-directory stock_folder folder-blue", "folder-download": "folder-downloads", "folder-pictures": "folder-images folder-photos",
    "folder-remote": "folder-network network-workgroup network-server-folder folder-ftp", "folder-videos": "folder-video",
    "folder-documents": "folder-text", "user-home": "folder-home", "folder-recent": "document-open-recent-folder folder-open-recent",
    "folder-publicshare": "folder-public", "folder-code": "folder-development",
}


# --- file types: a sheet with a colored band
def sheet(color, symbol=None, letters=None):
    defs = ('<linearGradient id="p" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#e3e8f4"/></linearGradient>'
            f'<linearGradient id="c" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{color[0]}"/><stop offset="1" stop-color="{color[1]}"/></linearGradient>')
    body = ('<path d="M12 11a6 6 0 016-6h19l15 15v33a6 6 0 01-6 6H18a6 6 0 01-6-6z" fill="url(#p)"/>'
            '<path d="M12.750 11A5.250 5.250 0 0118 5.750h18.700L51.250 20.300V53A5.250 5.250 0 0146 58.250H18A5.250 5.250 0 0112.750 53z" fill="none" stroke="#26304d" stroke-opacity=".14" stroke-width="1.500"/>'
            '<path d="M37 5l15 15H41a4 4 0 01-4-4z" fill="#c3cce0"/>')
    if symbol:
        glyph = ICONS[symbol].lstrip("~").replace("currentColor", "url(#c)")
        body += (f'<g transform="translate(17.600 23.500) scale(1.200)" fill="none" stroke="url(#c)" stroke-width="2" stroke-linecap="round" '
                 f'stroke-linejoin="round">{glyph}</g>')
    if letters:
        body += f'<rect x="7" y="33" width="{10 + 8.6 * len(letters)}" height="17" rx="4.500" fill="url(#c)"/>'
        body += "".join(letter(ch, 12 + 8.6 * i, 37) for i, ch in enumerate(letters))
    return wrap(body, defs)


# A tiny alphabet, so that no icon depends on an installed font
LETTERS = {
    "A": "M0 9L3 0l3 9M1 6h4", "B": "M0 0v9h3.300a2.500 2.500 0 000-4.800H0M0 0h3a2.100 2.100 0 010 4.200", "C": "M6 1.500A3.500 3.500 0 000 4.500a3.500 3.500 0 006 3",
    "D": "M0 0v9h2.200a4.500 4.500 0 000-9z", "E": "M5.500 0H0v9h5.500M0 4.500h4.500", "F": "M5.500 0H0v9M0 4.500h4.500", "G": "M6 1.500A3.500 3.500 0 000 4.500a3.500 3.500 0 006 2.700V5H3.700",
    "H": "M0 0v9M6 0v9M0 4.500h6", "I": "M3 0v9M1 0h4M1 9h4", "J": "M5 0v6.500a2.500 2.500 0 01-5 0", "K": "M0 0v9M5.700 0L0 5M2.200 3.200L6 9",
    "L": "M0 0v9h5.300", "M": "M0 9V0l3 5 3-5v9", "N": "M0 9V0l6 9V0", "O": "M3 0a3 3 0 00-3 3v3a3 3 0 006 0V3a3 3 0 00-3-3z", "P": "M0 9V0h3.200a2.600 2.600 0 010 5.200H0",
    "R": "M0 9V0h3.200a2.500 2.500 0 010 5H0M3 5l3 4", "S": "M5.700 1.300A3 3 0 003 0C1.300 0 .2.900.2 2.200 0 5.200 6 3.700 6 6.700 6 8.200 4.700 9 3 9A3.300 3.300 0 010 7.500",
    "T": "M0 0h6M3 0v9", "U": "M0 0v6a3 3 0 006 0V0", "V": "M0 0l3 9 3-9", "W": "M0 0l1.500 9L3 3.500 4.500 9 6 0", "X": "M0 0l6 9M6 0L0 9", "Y": "M0 0l3 4.500L6 0M3 4.500V9",
    "Z": "M0 0h6L0 9h6", "3": "M.5.800A3 3 0 013 0c1.700 0 2.700.9 2.700 2.200S4.700 4.300 3 4.300c1.800 0 3 .9 3 2.400S4.700 9 3 9A3.200 3.200 0 010 7.700", "7": "M0 0h6L2.200 9",
    "1": "M1 2l2-2v9", "#": "M2 0L1.300 9M4.700 0L4 9M0 3h6M0 6h6", "+": "M3 1.500v6M0 4.500h6", "4": "M4.500 9V0L0 6h6",
}


def letter(ch, x, y):
    return (f'<path transform="translate({x} {y})" d="{LETTERS[ch]}" fill="none" stroke="#fff" stroke-width="1.900" '
            f'stroke-linecap="round" stroke-linejoin="round"/>')


BLUE, RED, GREEN, ORANGE, VIOLET = ("#6aa5ff", "#3f63e8"), ("#ff8a8a", "#d9405f"), ("#5fd6a0", "#1f9668"), ("#ffbd6b", "#e07f2c"), ("#b79bff", "#7440ea")
PINK, TEAL, GRAY, YELLOW = ("#ff9ad5", "#c94bb8"), ("#5fd3d3", "#1c8b98"), ("#9aa7c4", "#5a6788"), ("#ffd76a", "#dd9a22")

# name: (color, symbol, letters, other names)
TYPES = {
    "text-x-generic": (GRAY, "text", None, "text-plain text-richtext text-x-log text-markdown text-x-readme text-x-copying"),
    "unknown": (GRAY, "help", None, "application-octet-stream empty application-x-zerosize"),
    "image-x-generic": (TEAL, "image", None, "image-png image-jpeg image-gif image-webp image-bmp image-tiff image-svg+xml image-avif image-heif image-x-icon"),
    "audio-x-generic": (PINK, "music", None, "audio-mpeg audio-flac audio-ogg audio-x-wav audio-mp4 audio-aac audio-x-flac audio-x-vorbis+ogg"),
    "video-x-generic": (RED, "film", None, "video-mp4 video-x-matroska video-webm video-quicktime video-x-msvideo video-mpeg"),
    "package-x-generic": (ORANGE, "archive", None, "application-zip application-x-tar application-x-compressed-tar application-x-7z-compressed application-vnd.rar application-x-rar application-gzip application-x-xz application-x-bzip application-x-archive application-x-compress application-x-zstd-compressed-tar"),
    "application-pdf": (RED, None, "PDF", "x-office-document-pdf application-postscript image-vnd.djvu"),
    "x-office-document": (BLUE, None, "DOC", "application-msword application-vnd.openxmlformats-officedocument.wordprocessingml.document application-vnd.oasis.opendocument.text application-rtf text-rtf"),
    "x-office-spreadsheet": (GREEN, None, "XLS", "application-vnd.ms-excel application-vnd.openxmlformats-officedocument.spreadsheetml.sheet application-vnd.oasis.opendocument.spreadsheet text-csv"),
    "x-office-presentation": (ORANGE, None, "PPT", "application-vnd.ms-powerpoint application-vnd.openxmlformats-officedocument.presentationml.presentation application-vnd.oasis.opendocument.presentation"),
    "x-office-drawing": (YELLOW, "brush", None, "application-vnd.oasis.opendocument.graphics"),
    "x-office-calendar": (RED, "calendar", None, "text-calendar"),
    "x-office-address-book": (GRAY, "user", None, "text-vcard text-x-vcard"),
    "text-html": (ORANGE, "globe", None, "application-xhtml+xml text-xml application-xml"),
    "text-x-script": (VIOLET, "code", None, "application-javascript text-javascript application-json text-css text-x-python text-x-csrc text-x-chdr text-x-c++src text-x-java application-x-yaml text-x-rust text-x-go application-x-php application-x-ruby application-x-perl text-x-sql application-typescript"),
    "application-x-shellscript": (GRAY, "terminal", None, "application-x-csh text-x-shellscript"),
    "application-x-powershell": (BLUE, None, "PS1", ""),
    "application-x-bat": (GRAY, None, "BAT", "application-x-ms-bat"),
    "application-x-ms-dos-executable": (BLUE, "windows-app", None, "application-x-msdownload application-vnd.microsoft.portable-executable application-x-dosexec application-x-ms-shortcut"),
    "application-x-msi": (VIOLET, None, "MSI", "application-x-ms-installer"),
    "application-x-executable": (GRAY, "settings", None, "application-x-pie-executable application-x-sharedlib application-x-object"),
    "application-vnd.appimage": (TEAL, "package", None, "application-x-iso9660-appimage"),
    "application-vnd.debian.binary-package": (ORANGE, None, "DEB", "application-x-deb"),
    "application-vnd.flatpak": (GRAY, "package", None, "application-vnd.flatpak.ref application-vnd.flatpak.repo"),
    "font-x-generic": (VIOLET, "font", None, "font-ttf font-otf application-x-font-ttf font-woff"),
    "application-x-cd-image": (GRAY, "disc", None, "application-x-iso9660-image application-x-raw-disk-image application-x-qemu-disk application-x-virtualbox-vdi"),
    "application-certificate": (GREEN, "shield-check", None, "application-pkix-cert application-x-x509-ca-cert application-pgp-keys application-pgp-signature"),
    "application-x-bittorrent": (GREEN, "download", None, ""),
    "application-epub+zip": (GREEN, "book", None, "application-x-mobipocket-ebook"),
    "application-x-sqlite3": (TEAL, "database", None, "application-vnd.oasis.opendocument.database application-x-sqlite2"),
    "application-x-maxtheme": (("#8fb4ff", "#8a5cff"), "palette", None, ""),
    "message-rfc822": (BLUE, "mail", None, "application-mbox"),
    "application-x-desktop": (GRAY, "external", None, ""),
}


# --- devices
def device(symbol, colors=("#c7d0e4", "#8390ae")):
    defs = f'<linearGradient id="d" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{colors[0]}"/><stop offset="1" stop-color="{colors[1]}"/></linearGradient>'
    return wrap(symbol, defs + '<linearGradient id="k" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#6a7796"/><stop offset="1" stop-color="#3b4563"/></linearGradient>'
                '<linearGradient id="s" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#7fb2ff"/><stop offset="1" stop-color="#7d5cf2"/></linearGradient>')


D, K = 'fill="url(#d)"', 'fill="url(#k)"'
SCREEN = f'<rect x="5" y="9" width="54" height="37" rx="5" {K}/><rect x="8" y="12" width="48" height="31" rx="2.500" fill="url(#s)"/><path d="M27 46h10l1.500 7h-13z" {D}/><rect x="20" y="52" width="24" height="4" rx="2" {D}/>'
DRIVE = f'<rect x="8" y="14" width="48" height="36" rx="6" {D}/><rect x="8" y="35" width="48" height="15" rx="6" {K}/><rect x="8" y="35" width="48" height="6" {K}/><circle cx="48" cy="43" r="2" fill="#5ddba0"/><path d="M14 43h16" stroke="#8d9abb" stroke-width="2.500" stroke-linecap="round"/>'
DEVICES = {
    "computer": (SCREEN, "video-display computer-symbolic-big user-desktop-pc"),
    "computer-laptop": (f'<path d="M12 14a4 4 0 014-4h32a4 4 0 014 4v28H12z" {K}/><rect x="15.500" y="13.500" width="33" height="25" rx="1.500" fill="url(#s)"/><path d="M4 42h56l-2 7a4 4 0 01-4 3H10a4 4 0 01-4-3z" {D}/><path d="M26 42h12l-1.500 3h-9z" fill="#6d7a99"/>', "laptop"),
    "drive-harddisk": (DRIVE, "drive-harddisk-system drive-harddisk-solidstate gnome-dev-harddisk"),
    "drive-windows": (DRIVE.replace("#5ddba0", "#7fb2ff") + '<g transform="translate(23.500 15.500) scale(.72)" fill="none" stroke="#4b57dd" stroke-width="2.300" stroke-linecap="round" stroke-linejoin="round">' + ICONS["windows-app"] + "</g>", ""),
    "drive-removable-media": (f'<rect x="22" y="6" width="20" height="15" rx="2.500" {D}/><path d="M27 12h3v3h-3zM34 12h3v3h-3z" fill="#5a6788"/><rect x="16" y="20" width="32" height="38" rx="7" {K}/><path d="M22 28h20" stroke="#8d9abb" stroke-width="2.500" stroke-linecap="round"/><circle cx="32" cy="48" r="2.300" fill="#5ddba0"/>', "drive-removable-media-usb media-removable drive-harddisk-usb"),
    "media-flash": (f'<path d="M16 12a5 5 0 015-5h17l10 10v35a5 5 0 01-5 5H21a5 5 0 01-5-5z" {K}/><path d="M22 12v8M28 12v8M34 12v8" stroke="#ffd76a" stroke-width="3.300" stroke-linecap="round"/><rect x="21" y="30" width="22" height="20" rx="2.500" {D}/>', "media-flash-sd-mmc"),
    "media-optical": (f'<circle cx="32" cy="32" r="26" {D}/><path d="M32 6a26 26 0 0122 12L37 28.500a6.500 6.500 0 00-5-3z" fill="url(#s)" opacity=".65"/><circle cx="32" cy="32" r="8" fill="#eef2fb"/><circle cx="32" cy="32" r="3.500" {K}/>', "drive-optical media-optical-dvd media-optical-audio"),
    "phone": (f'<rect x="17" y="4" width="30" height="56" rx="6" {K}/><rect x="20" y="8" width="24" height="44" rx="2" fill="url(#s)"/><path d="M28 56h8" stroke="#8d9abb" stroke-width="2" stroke-linecap="round"/>', "smartphone multimedia-player"),
    "camera-photo": (f'<path d="M6 22a5 5 0 015-5h8l3-5a3 3 0 012.500-1.500h15A3 3 0 0142 12l3 5h8a5 5 0 015 5v25a5 5 0 01-5 5H11a5 5 0 01-5-5z" {K}/><circle cx="32" cy="34" r="12.500" {D}/><circle cx="32" cy="34" r="8.500" fill="url(#s)"/>', "camera camera-web"),
    "printer": (f'<rect x="16" y="6" width="32" height="18" rx="2.500" fill="#eef2fb"/><rect x="6" y="20" width="52" height="26" rx="6" {D}/><rect x="14" y="36" width="36" height="21" rx="2.500" fill="#fff"/><path d="M20 43h24M20 49h15" stroke="#9aa7c4" stroke-width="2.500" stroke-linecap="round"/><circle cx="50" cy="28" r="2.200" fill="#1f9668"/>', "printer-network printer-remote document-print-device"),
    "scanner": (f'<rect x="6" y="32" width="52" height="20" rx="5" {K}/><path d="M9 32L45 12l4 5-24 15z" {D}/><rect x="12" y="40" width="26" height="4" rx="2" fill="url(#s)"/>', ""),
    "network-server": (f'<rect x="12" y="6" width="40" height="16" rx="4" {K}/><rect x="12" y="24" width="40" height="16" rx="4" {K}/><rect x="12" y="42" width="40" height="16" rx="4" {K}/><g fill="#5ddba0"><circle cx="45" cy="14" r="2.200"/><circle cx="45" cy="32" r="2.200"/><circle cx="45" cy="50" r="2.200"/></g><path d="M18 14h16M18 32h16M18 50h16" stroke="#8d9abb" stroke-width="2.500" stroke-linecap="round"/>', "network-wired-server"),
    "input-keyboard": (f'<rect x="4" y="17" width="56" height="31" rx="6" {D}/><g fill="#5a6788"><rect x="10" y="23" width="6" height="5" rx="1.300"/><rect x="19" y="23" width="6" height="5" rx="1.300"/><rect x="28" y="23" width="6" height="5" rx="1.300"/><rect x="37" y="23" width="6" height="5" rx="1.300"/><rect x="46" y="23" width="8" height="5" rx="1.300"/><rect x="10" y="31" width="8" height="5" rx="1.300"/><rect x="21" y="31" width="6" height="5" rx="1.300"/><rect x="30" y="31" width="6" height="5" rx="1.300"/><rect x="39" y="31" width="6" height="5" rx="1.300"/><rect x="48" y="31" width="6" height="5" rx="1.300"/><rect x="18" y="39" width="28" height="4.500" rx="1.300"/></g>', "preferences-desktop-keyboard-device"),
    "input-mouse": (f'<rect x="18" y="6" width="28" height="52" rx="14" {D}/><path d="M32 6v20M18 26h28" stroke="#5a6788" stroke-width="2"/><rect x="30" y="12" width="4" height="9" rx="2" {K}/>', "input-touchpad"),
    "input-gaming": (f'<path d="M20 18h24a14 14 0 0113.700 11.300l1.600 9.200a7 7 0 01-12.300 5.500L42 38H22l-5 6a7 7 0 01-12.300-5.500l1.600-9.200A14 14 0 0120 18z" {K}/><path d="M21 25v8M17 29h8" stroke="#c7d0e4" stroke-width="3" stroke-linecap="round"/><circle cx="41" cy="31.500" r="2.300" fill="#ff8a8a"/><circle cx="46.500" cy="26.500" r="2.300" fill="#7fb2ff"/>', ""),
    "audio-headphones": (f'<path d="M10 40V32a22 22 0 0144 0v8" fill="none" stroke="url(#k)" stroke-width="6" stroke-linecap="round"/><rect x="6" y="35" width="14" height="21" rx="6" fill="url(#s)"/><rect x="44" y="35" width="14" height="21" rx="6" fill="url(#s)"/>', "audio-headset"),
    "audio-speakers": (f'<rect x="16" y="5" width="32" height="54" rx="7" {K}/><circle cx="32" cy="39" r="10.500" {D}/><circle cx="32" cy="39" r="4" {K}/><circle cx="32" cy="17" r="5" {D}/>', "audio-card"),
    "audio-input-microphone": (f'<rect x="23" y="5" width="18" height="32" rx="9" fill="url(#s)"/><path d="M14 29a18 18 0 0036 0M32 47v10M22 58h20" fill="none" stroke="url(#k)" stroke-width="4.500" stroke-linecap="round"/>', ""),
    "network-wired": (f'<rect x="22" y="6" width="20" height="16" rx="3.500" fill="url(#s)"/><rect x="5" y="42" width="20" height="16" rx="3.500" {K}/><rect x="39" y="42" width="20" height="16" rx="3.500" {K}/><path d="M32 22v10M15 42v-6a4 4 0 014-4h26a4 4 0 014 4v6" fill="none" stroke="#8d9abb" stroke-width="3.500"/>', "network-transmit-receive"),
    "battery": (f'<rect x="6" y="20" width="48" height="25" rx="6" {K}/><rect x="10" y="24" width="33" height="17" rx="3" fill="#5ddba0"/><rect x="55" y="27" width="4" height="11" rx="2" {D}/>', "battery-full battery-good"),
}


def trash(full):
    body = ('<path d="M14 18h36l-3 36a5 5 0 01-5 4.500H22a5 5 0 01-5-4.500z" fill="url(#d)" opacity=".94"/>'
            '<path d="M24 27l1.300 23M32 27v23M40 27l-1.300 23" stroke="#5a6788" stroke-width="2.800" stroke-linecap="round" opacity=".7"/>'
            f'<rect x="10" y="12" width="44" height="7" rx="3.500" {K}/><path d="M25 12V9.500A3.500 3.500 0 0128.500 6h7A3.500 3.500 0 0139 9.500V12" fill="none" stroke="#3a445f" stroke-width="3.200"/>')
    if full:
        body = ('<path d="M20 20l4-13 10 3-2 10zM33 18l5-12 9 5-4 9z" fill="#eef2fb"/><path d="M27 9l5 1.500M40 10l4 2" stroke="#9aa7c4" stroke-width="2" stroke-linecap="round"/>' +
                body.split('<rect x="10" y="12"')[0] + f'<rect x="11" y="17" width="42" height="5" rx="2.500" {K}/>')
    return device(body)


# --- signs for messages
def sign(colors, symbol):
    defs = f'<linearGradient id="c" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{colors[0]}"/><stop offset="1" stop-color="{colors[1]}"/></linearGradient>'
    return wrap(f'<circle cx="32" cy="32" r="27" fill="url(#c)"/>{symbol}', defs)


DOT = '<circle cx="32" cy="{y}" r="3.400" fill="#fff"/>'
SIGNS = {
    "dialog-information": sign(BLUE, f'<path d="M32 30v15" {S} stroke-width="6"/>' + DOT.format(y=20)),
    "dialog-warning": sign(ORANGE, f'<path d="M32 18v16" {S} stroke-width="6"/>' + DOT.format(y=45)),
    "dialog-error": sign(RED, f'<path d="M23.500 23.500l17 17M40.500 23.500l-17 17" {S} stroke-width="6"/>'),
    "dialog-question": sign(VIOLET, f'<path d="M25 25.500a7.200 7.200 0 1111.500 5.800C33.700 33.300 32 34.500 32 37" {S} stroke-width="5.500"/>' + DOT.format(y=46)),
    "dialog-password": sign(GRAY, line("key", 2.2, 1.4)),
    "emblem-default": sign(GREEN, f'<path d="M21 33l8 8 15-17" {S} stroke-width="6"/>'),
    "emblem-symbolic-link": sign(BLUE, f'<path d="M20 44c0-11 7-17 21-17M31.500 16.500L42 27 31.500 37.500" {S} stroke-width="6"/>'),
}
SIGN_ALIASES = {"dialog-password": "dialog-authentication system-lock-screen", "emblem-default": "dialog-ok-big emblem-ok security-high-big emblem-mounted",
                "dialog-information": "emblem-information", "dialog-warning": "emblem-warning emblem-important", "dialog-error": "emblem-error"}
