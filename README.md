# MaxOS

A 64-bit desktop system for people who come from Windows or from another Linux. It is based on Debian, starts from a USB drive, and installs in a few plain steps.

- **Looks and works like home:** taskbar, Start menu, window snapping, virtual desktops, a task manager, and Settings that can change everything you see.
- **Runs your programs:** Linux apps from the App Store, and Windows programs by a double-click.
- **One terminal for both worlds:** `ls`, `dir`, `ipconfig` and `Get-Process` work side by side.
- **Light:** no blur or animation on weak computers, full glass on strong ones.
- **Keeps itself up to date:** updates are prepared in a copy, and a computer that doesn't start with one goes back by itself.

![The desktop of MaxOS with the Start menu open](docs/screenshots/glass-start-menu.jpg)

More pictures are in [docs/SCREENSHOTS.md](docs/SCREENSHOTS.md). What works, and what does not, is in [PARITY.md](PARITY.md).
[STATUS.md](STATUS.md) says how far the work is.

## Build it

One command, from the folder of the project. The ISO and the USB Maker appear in `out/`.

| | Windows 11 | Linux |
|---|---|---|
| Command | `.\build.cmd` | `sudo ./build.sh` |
| Needed before | WSL: `wsl --install --no-distribution` in a terminal opened as administrator, then a restart | on Debian 13 nothing; elsewhere `debootstrap` and `systemd-container` |
| Free space | 30 GB | 30 GB |
| Time | about 30 minutes with 12 threads | the same |

It needs the internet: Debian's packages and the sources in `build/sources.list` are fetched, and each is checked by signature or checksum. On Windows, everything stays in `.wsl/` inside the project; `wsl --unregister MaxOS-Build` removes it again.

`.\build.cmd try` (or `sudo ./build.sh try`) opens the finished ISO in a window, as a computer inside your computer. There you can use it and install it without any risk.

`sudo ./build.sh test` (or `.\build.cmd test`) installs the ISO in virtual machines and tries it out. That needs `/dev/kvm`, and 16 GB of memory are better than 8.

| Folder | What is in it |
|---|---|
| `packages/` | the parts of MaxOS |
| `image/` | what the system consists of |
| `build/` | the scripts that build packages and the ISO |
| `release/` | where and with which news it is published |
| `tests/` | everything is tested in virtual machines |
| `tools/` | the publishing pipeline ([docs/UPDATES.md](docs/UPDATES.md)) |

## Licences

The source of MaxOS is under the GNU General Public License, version 3 or later ([LICENSE](LICENSE)). The window manager is a changed labwc and stays under version 2. The artwork is under CC BY-SA 4.0. Every package names the licences of the software it brings along in `/usr/share/doc`.
