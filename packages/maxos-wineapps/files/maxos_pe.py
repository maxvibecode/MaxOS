# SPDX-License-Identifier: GPL-3.0-or-later
"""Reads Windows files without Windows: programs (.exe, .dll), setup packages (.msi), shortcuts
(.lnk) and icons (.ico). Only reads what it needs, so large installers cost nothing."""
import mmap
import os
import re
import struct
import subprocess
import zlib

I386, X64, ARM64 = 0x14C, 0x8664, 0xAA64


class Broken(ValueError):
    pass


class Program:
    """An .exe or .dll."""

    def __init__(self, path):
        self.path = path
        self.size = os.path.getsize(path)
        with open(path, "rb") as f:
            if self.size < 64 or f.read(2) != b"MZ":
                raise Broken("not a Windows program")
            self.data = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        d = self.data
        self.header = struct.unpack_from("<I", d, 0x3C)[0]
        self.bits = self.machine = 0
        self.dotnet = self.console = self.driver = False
        self.sections, self.end = [], self.size
        kind = d[self.header:self.header + 2] if self.header + 24 < self.size else b""
        if kind != b"PE":
            self.bits = 16  # for MS-DOS (no second header) or Windows 3 ("NE")
            self.dos = kind not in (b"NE", b"LE", b"LX")
            return
        self.machine, count, _, _, _, size, _ = struct.unpack_from("<HHIIIHH", d, self.header + 4)
        head = self.header + 24
        self.bits = 64 if struct.unpack_from("<H", d, head)[0] == 0x20B else 32
        system = struct.unpack_from("<H", d, head + 68)[0]
        self.console, self.driver = system == 3, system == 1
        folders = head + (112 if self.bits == 64 else 96)
        self.folders = [struct.unpack_from("<II", d, folders + 8 * i) for i in range(min(16, struct.unpack_from("<I", d, folders - 4)[0]))]
        self.dotnet = len(self.folders) > 14 and self.folders[14][0] != 0
        self.end = 0
        for i in range(count):
            at = head + size + 40 * i
            name = d[at:at + 8].rstrip(b"\0").decode("latin-1")
            length, address, raw, offset = struct.unpack_from("<IIII", d, at + 8)
            self.sections.append((name, address, max(length, raw), offset, raw))
            self.end = max(self.end, offset + raw)

    def at(self, address):
        """Where in the file something is that the program finds at this address."""
        for _, start, length, offset, _ in self.sections:
            if start <= address < start + length:
                return address - start + offset
        raise Broken("address outside of the file")

    def resources(self, kind):
        """{number or name: (offset, size)} of the first language of every resource of a kind."""
        if len(getattr(self, "folders", [])) < 3 or not self.folders[2][0]:
            return {}
        d, base = self.data, self.at(self.folders[2][0])

        def entries(offset):
            named, numbered = struct.unpack_from("<HH", d, base + offset + 12)
            for i in range(min(named + numbered, 4096)):
                name, target = struct.unpack_from("<II", d, base + offset + 16 + 8 * i)
                if name & 0x80000000:
                    at = base + (name & 0x7FFFFFFF)
                    name = d[at + 2:at + 2 + 2 * struct.unpack_from("<H", d, at)[0]].decode("utf-16-le", "replace")
                yield name, target
        found = {}
        try:
            for name, target in entries(0):
                if name != kind:
                    continue
                for number, inside in entries(target & 0x7FFFFFFF):
                    for _, leaf in entries(inside & 0x7FFFFFFF):
                        address, size = struct.unpack_from("<II", d, base + leaf)
                        found[number] = (self.at(address), size)
                        break
        except (struct.error, Broken):
            pass
        return found

    def imports(self):
        """Names of the libraries the program needs from the start."""
        found, d = set(), self.data
        if len(getattr(self, "folders", [])) < 2 or not self.folders[1][0]:
            return found
        at = self.at(self.folders[1][0])
        for i in range(400):
            name = struct.unpack_from("<IIIII", d, at + 20 * i)[3]
            if not name:
                break
            start = self.at(name)
            found.add(d[start:d.find(b"\0", start)].decode("latin-1").lower())
        return found

    def version(self):
        """What the maker wrote into the file: ProductName, CompanyName, ProductVersion ..."""
        found = {}
        for offset, size in self.resources(16).values():
            text = self.data[offset:offset + size].decode("utf-16-le", "replace")
            for m in re.finditer(r"\x01\x00?([A-Z][A-Za-z]{3,24})\x00+([^\x00]{1,300})\x00", text):
                found.setdefault(m[1], m[2].strip())
            # Strings start behind two lengths and a type; the simple search misses odd ones
            for key in ("ProductName", "FileDescription", "CompanyName", "ProductVersion", "FileVersion", "OriginalFilename", "InternalName"):
                m = re.search(key + r"\x00+([^\x00]{1,300})\x00", text)
                if m and key not in found and m[1].strip():
                    found[key] = m[1].strip()
            break
        return {k: v for k, v in found.items() if v.isprintable()}

    def icon(self, number=None):
        """The icon that belongs to the program, as an .ico file."""
        groups, pictures = self.resources(14), self.resources(3)
        if not groups:
            return None
        if number is None:
            group = next(iter(groups.values()))
        elif number < 0:
            group = groups.get(-number)
        else:
            group = list(groups.values())[number] if number < len(groups) else None
        if not group:
            return None
        d, (at, size) = self.data, group
        count = struct.unpack_from("<H", d, at + 4)[0]
        head, body = b"", b""
        parts = []
        for i in range(count):
            if 6 + 14 * (i + 1) > size:
                break
            entry = d[at + 6 + 14 * i:at + 20 + 14 * i]
            where = pictures.get(struct.unpack_from("<H", entry, 12)[0])
            if where:
                parts.append((entry[:12], d[where[0]:where[0] + where[1]]))
        for entry, picture in parts:
            head += entry[:8] + struct.pack("<II", len(picture), 6 + 16 * len(parts) + len(body))
            body += picture
        return struct.pack("<HHH", 0, 1, len(parts)) + head + body if parts else None

    def installer(self):
        """Which tool made this setup program: nullsoft, inno, burn, installshield, squirrel, 7z, other. None: not a setup."""
        d = self.data
        if any(name == ".wixburn" for name, *_ in self.sections):
            return "burn"
        behind = d[self.end:self.end + 4096] if self.end < self.size else b""
        if b"NullsoftInst" in behind or d.find(b"\xef\xbe\xad\xdeNullsoftInst", self.end) >= 0:
            return "nullsoft"
        if d.find(b"Inno Setup Setup Data", 0, min(self.size, self.end + 4 << 20)) >= 0 or 11111 in self.resources(10) or b"idska32" in behind:
            return "inno"
        about = self.version()
        words = " ".join(about.values()) + " " + os.path.basename(self.path)
        if "InstallShield" in words:
            return "installshield"
        if d.find(b"SquirrelSetup", 0, min(self.size, 4 << 20)) >= 0 or b"S\0q\0u\0i\0r\0r\0e\0l\0" in d[:min(self.size, 2 << 20)]:
            return "squirrel"
        if behind[:4] in (b"Rar!", b"PK\3\4") or b"Rar!\x1a\x07" in behind:  # an archive that unpacks itself and often starts a setup
            return "archive"
        if behind[:6] in (b"7z\xbc\xaf\x27\x1c", b";!@Ins") or b";!@Install@!UTF-8!" in behind:
            return "7z"
        if re.search(r"(?i)\b(set-?up|install(er)?|bootstrapper|web ?installer)\b|(setup|install(er)?)([-_ .(]|\d|$)", words) and not re.search(r"(?i)uninstall", words):
            return "other"
        return None

    def wants_admin(self):
        for offset, size in self.resources(24).values():
            return b"requireAdministrator" in self.data[offset:offset + size]
        return False


# ---------------------------------------------------------------- icons

def png(width, height, rows):
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    raw = b"".join(b"\0" + row for row in rows)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")


def bitmap(data):
    """A picture inside an .ico file (a bitmap without its file header) as PNG."""
    size, width, height, _, depth, packed = struct.unpack_from("<IiiHHI", data, 0)
    used = struct.unpack_from("<I", data, 32)[0]
    height //= 2
    if packed or not 0 < width <= 1024 or not 0 < height <= 1024 or depth not in (1, 4, 8, 24, 32):
        raise Broken("unknown picture")
    at, palette = size, []
    if depth <= 8:
        count = used or 1 << depth
        palette = [data[at + 4 * i + 2:at + 4 * i + 3] + data[at + 4 * i + 1:at + 4 * i + 2] + data[at + 4 * i:at + 4 * i + 1] for i in range(count)]
        at += 4 * count
    line, mask_line = (width * depth + 31) // 32 * 4, (width + 31) // 32 * 4
    mask = at + line * height
    clear = depth < 32 or not any(data[at + 3:at + line * height:4])  # old icons keep the shape in a second picture
    rows = []
    for y in range(height - 1, -1, -1):
        row = data[at + y * line:at + (y + 1) * line]
        out = bytearray(4 * width)
        if depth == 32:
            out[0::4], out[1::4], out[2::4], out[3::4] = row[2:4 * width:4], row[1:4 * width:4], row[0:4 * width:4], row[3:4 * width:4]
        elif depth == 24:
            out[0::4], out[1::4], out[2::4] = row[2:3 * width:3], row[1:3 * width:3], row[0:3 * width:3]
        else:
            for x in range(width):
                byte = row[x * depth // 8]
                index = byte >> (8 - depth - x * depth % 8) & (1 << depth) - 1
                out[4 * x:4 * x + 3] = palette[index] if index < len(palette) else b"\0\0\0"
        if clear:
            bits = data[mask + y * mask_line:mask + (y + 1) * mask_line]
            for x in range(width):
                out[4 * x + 3] = 0 if x // 8 < len(bits) and bits[x // 8] >> 7 - x % 8 & 1 else 255
        rows.append(bytes(out))
    return png(width, height, rows)


def best_picture(ico, wanted=256):
    """The PNG of the picture in an .ico file that fits a size best: (width, data)."""
    if len(ico) < 22 or ico[:4] != b"\0\0\1\0":
        raise Broken("not an icon")
    entries = []
    for i in range(struct.unpack_from("<H", ico, 4)[0]):
        width, _, _, _, _, depth, size, offset = struct.unpack_from("<BBBBHHII", ico, 6 + 16 * i)
        entries.append((width or 256, depth, ico[offset:offset + size]))
    entries.sort(key=lambda e: (e[0] >= wanted, -e[0] if e[0] >= wanted else e[0], e[1]), reverse=True)
    for width, _, data in entries:
        try:
            if data[:8] == b"\x89PNG\r\n\x1a\n":
                return struct.unpack_from(">I", data, 16)[0], bytes(data)
            return width, bitmap(data)
        except (Broken, struct.error, IndexError):
            continue
    raise Broken("no usable picture")


# ---------------------------------------------------------------- shortcuts

class Link:
    """A .lnk file."""

    def __init__(self, path):
        with open(path, "rb") as f:
            d = f.read(1 << 20)
        if d[:4] != b"\x4c\0\0\0" or len(d) < 76:
            raise Broken("not a shortcut")
        self.path = path
        flags = struct.unpack_from("<I", d, 20)[0]
        self.icon_number = struct.unpack_from("<i", d, 56)[0]
        self.target = self.name = self.folder = self.arguments = self.icon = ""
        self.advertised = False
        at = 76
        if flags & 1:  # list of shell items
            size = struct.unpack_from("<H", d, at)[0]
            self.target = self.items(d[at + 2:at + 2 + size])
            at += 2 + size
        if flags & 2:  # the plain path
            size, head, what, _, local, _, rest = struct.unpack_from("<IIIIIII", d, at)
            if what & 1:
                wide = struct.unpack_from("<I", d, at + 28)[0] if head >= 0x24 else 0
                base = self.wide(d, at + wide) if wide else self.narrow(d, at + local)
                tail = self.wide(d, at + struct.unpack_from("<I", d, at + 32)[0]) if head >= 0x24 else self.narrow(d, at + rest)
                self.target = base + tail or self.target
            at += size
        for bit, name in ((4, "name"), (8, "relative"), (16, "folder"), (32, "arguments"), (64, "icon")):
            if flags & bit:
                size = struct.unpack_from("<H", d, at)[0]
                at += 2
                text = d[at:at + 2 * size].decode("utf-16-le", "replace") if flags & 0x80 else d[at:at + size].decode("cp1252", "replace")
                at += (2 if flags & 0x80 else 1) * size
                setattr(self, name, text.split("\0")[0])
        while at + 8 <= len(d):
            size, kind = struct.unpack_from("<II", d, at)
            if size < 8:
                break
            if kind == 0xA0000001 and size >= 788 and not self.target:
                self.target = d[at + 268:at + 788].decode("utf-16-le", "replace").split("\0")[0]
            elif kind == 0xA0000006:
                self.advertised = True  # belongs to an .msi, which knows the program
            elif kind == 0xA0000007 and size >= 788 and not self.icon:
                self.icon = d[at + 268:at + 788].decode("utf-16-le", "replace").split("\0")[0]
            at += size
        self.target = self.target.split("\0")[0]

    @staticmethod
    def narrow(d, at):
        return d[at:d.index(b"\0", at)].decode("cp1252", "replace")

    @staticmethod
    def wide(d, at):
        end = at
        while d[end:end + 2] not in (b"\0\0", b""):
            end += 2
        return d[at:end].decode("utf-16-le", "replace")

    @staticmethod
    def items(d):
        """A path from shell items, for shortcuts that carry nothing else."""
        parts, at = [], 0
        while at + 2 <= len(d):
            size = struct.unpack_from("<H", d, at)[0]
            if size < 3:
                break
            item = d[at:at + size]
            kind = item[2] & 0x70
            if kind == 0x20 and size > 5:
                parts.append(item[3:6].decode("cp1252", "replace").rstrip("\0\\"))
            elif kind == 0x30 and size > 14:
                name = item[14:].split(b"\0")[0].decode("cp1252", "replace")
                long = item.find(b"\x04\0\xef\xbe")
                if long > 0:
                    offset = struct.unpack_from("<H", item, size - 2)[0]
                    version = struct.unpack_from("<H", item, offset + 2)[0] if offset + 4 < size else 0
                    start = offset + (20 if version < 7 else 38 if version < 8 else 42 if version < 9 else 46)
                    text = item[start:].decode("utf-16-le", "replace").split("\0")[0] if start < size else ""
                    name = text if text.isprintable() and text else name
                parts.append(name)
            at += size
        return "\\".join(parts)


# ---------------------------------------------------------------- setup packages

def package(path):
    """Name and maker of an .msi, from the summary every one carries."""
    try:
        said = subprocess.run(["file", "-b", path], capture_output=True, text=True, timeout=10, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return {}
    found = {}
    for key, name in (("Subject", "ProductName"), ("Author", "CompanyName"), ("Title", "title"), ("Template", "for")):
        m = re.search(rf", {key}: (.*?)(?=, [A-Z][A-Za-z /]+: |$)", said)
        if m and m[1].strip():
            found[name] = m[1].strip()
    if found.get("ProductName", "").lower() in ("", "installation database"):
        found["ProductName"] = found.get("title", "") if "database" not in found.get("title", "").lower() else ""
    return found


def is_package(path):
    with open(path, "rb") as f:
        return f.read(8) == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
