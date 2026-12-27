# PARITY: what Windows 11 and Linux desktops can do, and MaxOS

This list is the measure for "everything is preserved". It shows what works, how, what proves it, and every gap that is known.

| Mark | Meaning |
|---|---|
| **Native** | Works in MaxOS itself. "From the App Store" means one click or `app install NAME` away, not preinstalled |
| **Wine** | The Windows program runs through the built-in compatibility layer |
| **VM** | Needs the Windows virtual machine and your own Windows licence |
| **Missing** | Possible, but MaxOS does not have it yet |
| **Not possible** | Can't work, with the reason |

**Proof** names an automatic test, or says *seen* (used by hand in a virtual machine) or *untested*. The tests:
`run` = `tests/run.py` (installing), `update` = `tests/update.py`, `devices` = `tests/devices.py`, `desktop` = `tests/desktop.py`
(works through the desktop with pointer and keyboard and reads the screen), `apps` = `tests/apps.py`, `windows` = `tests/windows.py`
(16 real Windows programs), `games` = `tests/games.py` (DirectX), `check` = `tests/check_guest.py` (inside an installed system), `drivers` = `tests/drivers.py`
(unusual computers), `hundred` and `terminal` =
`packages/maxos-terminal/test/`. The word behind it is the scenario or check.

Two limits apply to everything below. **All tests ran in virtual machines:** no real graphics card, laptop, phone or printer was
used; the devices in `devices` are pretended by the Linux kernel and QEMU. **The Windows virtual machine was never tried with a
real Windows,** because no Windows disc image was there; its parts were tested one by one.

## The gaps that matter most

| What | Mark | Why, and what helps |
|---|---|---|
| Games with cheat protection in the Windows kernel: Valorant and League of Legends (Vanguard), Call of Duty (Ricochet), Battlefield 6, Madden NFL and EA SPORTS FC (Javelin) | Not possible | The protection is a Windows kernel driver, and a virtual machine is refused as well. Only the maker can change that: EA is looking for people to bring Javelin to Linux, nothing is out. Keep Windows beside MaxOS for these |
| Games whose maker has not allowed Linux in BattlEye or Easy Anti-Cheat, such as PUBG | Not possible | Both systems support Linux, but every maker has to switch it on for its game |
| Hardware whose only driver is for Windows: some fingerprint readers, capture cards, RGB and control programs, older scanners, special devices | Not possible | A Windows driver can't run in the Linux kernel. USB devices can be passed to the Windows virtual machine by hand (untested) |
| Apps from the Microsoft Store (UWP, MSIX), Xbox app, PC Game Pass | VM | They need parts of Windows that Wine doesn't have. Many have a web version, and Xbox Cloud Gaming runs in the browser. Game Pass games are usually too slow in the virtual machine |
| Microsoft 365 desktop programs (Word, Excel, Outlook) | VM | Current versions don't install with Wine. The web versions run in Firefox, and LibreOffice is in the App Store |
| Adobe Creative Cloud | VM | Its installer and licence service don't work with Wine |
| Hibernation (switching off with everything still open) | Not possible with Secure Boot | The Linux kernel forbids it there, because the saved memory could be changed. MaxOS sleeps instead, and at 2 % battery it shuts down in good order |
| HDR | Missing | The window manager's drawing (glass effects) works with 8 bits per color |
| Signing in with fingerprint or face | Missing | Debian has `fprintd` for some readers; MaxOS does not set it up |
| Controlling this computer from another one with a picture (Remote Desktop host) | Missing | MaxOS connects to others, but can't be controlled itself. RustDesk from the App Store does it; signing in with SSH is built in |
| MaxOS's own screens in other languages | Missing | They are English. Apps, dates, numbers and keyboards follow your language |

## Installing, starting, updating

| Feature | Mark | Proof or reason |
|---|---|---|
| One file for a USB drive, live desktop to try it | Native | `run` all scenarios |
| Starts on UEFI with Secure Boot on, UEFI, and BIOS computers | Native | `run` secureboot, encrypted, bios |
| Starts on tablets and PCs with 32-bit UEFI | Native | `run` tablet. MaxOS does not call such firmware while it runs, because that can crash the kernel with 4 GB of memory or more. So the firmware's settings only open with its own key at the start |
| USB Maker for Windows and Linux (like Media Creation Tool) | Native | seen with a pretended drive; writing a real one from Windows is untested. The download address comes with the first release |
| Installing without internet, in plain words | Native | `run` |
| Erase the disk, beside Windows, or by hand | Native | `run` bios, beside, beside-bios, by-hand |
| Shrinking a BitLocker drive to make space | Not possible | Only Windows can do that. The installer notices it and says so (`run` bitlocker) |
| Encrypted disk with a passphrase | Native | `run` encrypted |
| Disk that unlocks by itself with the TPM (Windows device encryption) | Missing | MaxOS asks for the passphrase at every start |
| Moving files and settings over from Windows | Native in part | Files opens the Windows drive; there is no transfer assistant |
| Automatic updates of system, drivers, firmware, apps and Windows layer | Native | `update` alone, line, driver, firmware, apps |
| Updates install at a restart, never in the middle of work or a game | Native | `update` in-use, game, night |
| A bad update is undone by itself, also a bad kernel | Native | `update` desktop-broken, sign-in-broken, kernel-refused, kernel-blind, power |
| Going back by hand from the boot menu or Settings (System Restore) | Native | `run` secureboot, `check` restore |
| Major versions without reinstalling | Native | `update` next-major |
| Update history, pause, active hours, test channel | Native | seen; `update` |
| Repair without a USB drive | Native | second kernel, restore points and "safe graphics" in the boot menu; seen |
| "Reset this PC" with keeping files | Missing | Restore points undo system changes; a full reset means installing again |
| Windows To Go, network installation, unattended setup files | Missing | |

## Desktop and windows

| Feature | Mark | Proof or reason |
|---|---|---|
| Taskbar with pinned and running programs, previews, number of windows, attention mark | Native | `desktop` menus, arrange; seen |
| Taskbar on any side, centered or left, sizes, hiding | Native | `desktop` look; seen |
| Start menu with pinned programs, all programs, recent files, search | Native | `desktop` menus; seen |
| Search for programs, files, settings and calculations | Native | `desktop` menus. Files are found by name, not by their content |
| Web results and advertising in search | Not there on purpose | |
| Quick settings, notifications, calendar, do not disturb | Native | `devices` power, `desktop` tools; seen |
| Snapping to halves and quarters, layouts at the maximize button and Win+Z, suggestion for the other side | Native | `desktop` arrange |
| Snap groups (several windows come back together) | Missing | |
| Virtual desktops, Task view, moving windows between them | Native | `desktop` desks |
| Alt+Tab, Win shortcuts as in Windows, own shortcuts, switching them off | Native | `desktop` arrange and shortcuts; Win+F1 shows them all |
| Touchpad gestures with three and four fingers | Native | `devices` touchpad: Task view, desktop, switching windows and desktops |
| Several displays, main display, scale and rotation for each, Win+P | Native | seen with two pretended displays |
| Sharp programs at 125 % or 150 % | Native in part | Older Linux programs (X11) and Windows programs look slightly soft |
| Variable refresh rate | Native | setting is there; needs a real display, untested |
| Night light, dark and light mode | Native | seen |
| Color profiles for displays (ICC) | Missing | |
| Widgets board | Missing | |
| Copilot, Recall, Click to Do | Not possible | Services of Microsoft that belong to Windows. Copilot's web version works in the browser |
| Clipboard history (Win+V), emoji (Win+.), Run (Win+R) with Windows names and paths | Native | `desktop` tools |
| Clipboard and settings on all your computers | Missing | There is no MaxOS account. A theme file can be shared by hand |
| Screenshots of screen, window or area, screen recorder (Snipping Tool) | Native | `desktop` tools; recording is untested for sound |
| Lock screen, several people | Native | `desktop` people |
| Switching between people while the programs of both stay open | Native | `desktop` switch. Turning the computer off asks first while somebody else is signed in |
| Messages on the lock screen, off unless you want them | Native | `desktop` noise |
| Colors, glass, corners, fonts, icons, pointers, sounds, wallpaper, slideshow; everything in one theme file | Native | `desktop` look; seen. Commands in a theme file from somebody else are left out unless you agree |
| Programs that change the Windows taskbar or Start menu (Start11, Rainmeter, ExplorerPatcher) | Not possible | They change parts of Windows. MaxOS's own settings cover most of it |

## Files and drives

| Feature | Mark | Proof or reason |
|---|---|---|
| File manager with tabs, split view, side bar, thumbnails, search | Native | seen |
| NTFS, exFAT, FAT32, ext4, Btrfs, XFS: read and write | Native | `check` drives, `devices` plugged |
| BitLocker drives: open with password or recovery key, read and write | Native | `devices` plugged, with two drives that a real Windows had encrypted |
| Making a BitLocker drive, changing its password | Not possible | Only Windows can. New drives can be encrypted the Linux way |
| ReFS, Dev Drive, Storage Spaces | Not possible | Windows' own formats without a free driver. LVM, mdadm and Btrfs combine disks |
| ISO files, ZIP, 7z, RAR, TAR | Native | `desktop` programs, `check` app_kinds |
| Network folders of Windows, NAS and Linux (SMB, NFS, SFTP, WebDAV) | Native | `check` shares; seen |
| Sharing own folders, visible in Windows' Network view | Native | `devices` shared |
| Recycle Bin, properties, file permissions | Native | `desktop` programs; seen |
| Compressed and encrypted files on NTFS (EFS) | Not possible | The keys belong to the Windows account. Compressed NTFS files can be read |
| OneDrive, Google Drive, iCloud in the file manager | Native in part | From the App Store or the terminal (`onedrive`, `rclone`); iCloud only in the browser. Untested |
| File History, Windows Backup | Native, from the App Store | Déjà Dup, Pika Backup. MaxOS's restore points keep the system, not your files |
| Disk clean-up, disk management, checking drives | Native | seen |
| Drive letters and paths such as `C:\Users` | Native | `hundred`; in the terminal, the file window and Windows programs |

## Programs

| Feature | Mark | Proof or reason |
|---|---|---|
| `.exe` and `.msi` by double-click, with Start menu entries and file types | Wine | `windows`: 7-Zip, Notepad++, VLC, IrfanView, WinSCP, PuTTY, Kodi, Audacity, WinRAR, SumatraPDF, Everything, MPC-HC, foobar2000, KeePass, Greenshot, Steam |
| 32-bit Windows programs | Wine | `windows` WinSCP, Greenshot, Steam (WoW64, without 32-bit Linux parts) |
| 16-bit Windows programs | Wine | supported by Wine since version 11; untested |
| .NET Framework and .NET programs | Wine | `windows` KeePass, Greenshot |
| DirectX 8 to 12, OpenGL, Vulkan | Wine | `games`: Direct3D 9 (32-bit), 11 and 12 draw the right picture over the whole screen, each with DXVK/VKD3D-Proton, with the older DXVK and with Wine's own way, in Lite, Balanced and Full. `windows` Kodi, MPC-HC. The processor drew in all of them; real cards untested |
| Uninstalling Windows programs from Settings and Start | Wine | `apps` windows (PuTTY from Start, 7-Zip from the list); `windows` all |
| Asking before a downloaded program runs (SmartScreen) | Native | seen. There is no list of known bad programs behind it |
| Windows services and drivers of a program | Not possible | Wine runs plain services, but no kernel drivers. That stops virus scanners, VPN clients with own drivers, virtual sound and cheat protection |
| Programs that Wine can't run | VM | One click sets it up; shows single windows with Windows Pro or Enterprise, the whole desktop with Home. Untested with a real Windows |
| Debian's packages, Flatpak, AppImage, `.deb` files | Native | `check` app_kinds, search, install; `update` apps |
| Snap packages | Native, by hand | `app install snapd`; untested |
| Android apps | Missing | Microsoft ended them on Windows as well. Waydroid exists for Linux; untested |
| `winget`, Chocolatey habits | Native | `app` does the same for every source and understands `winget install` |
| Browser with DRM video, sync and add-ons | Native | Firefox. Chrome, Edge and Brave are in the App Store. Netflix shows at most 720p to 1080p in Linux browsers |
| Mail and calendar, office, photos, notes, paint, camera, clock, voice recorder | Native, from the App Store | Not preinstalled, to keep MaxOS lean |
| Pictures, films and music, PDF, text editor, archives, calculator | Native | `desktop` programs; seen |
| Web apps as own windows | Missing | Firefox doesn't offer them on Linux; Chrome and Edge from the App Store do |

## Games

| Feature | Mark | Proof or reason |
|---|---|---|
| Steam with Proton | Native, from the App Store | installs; no game was played, because the test machines have no graphics card |
| Epic, GOG, Amazon, discs, emulators | Native, from the App Store | Heroic, Lutris, RetroArch; untested |
| Games from a disc or download by double-click | Wine | like other programs; no large game tried |
| Right driver and right DirectX translation for the graphics card, chosen by itself | Native | a table of 68 made-up computers; `games` for the three ways of drawing; real cards untested |
| NVIDIA's driver, newest and 580 series (GeForce 750 to 1000) | Native | installing, starting with it and removing it in a VM; no real card |
| GeForce 600, 700 and older | Native in part | Only the slow free driver: NVIDIA's own one ended |
| Game mode: game first, full power, no notifications | Native | `update` game (no updates while a game runs); gain not measured |
| Frames per second (Game Bar) | Native, on demand | MangoHud, offered in Settings |
| Recording and streaming | Native, from the App Store | OBS Studio; the built-in recorder is for short clips |
| Xbox, PlayStation, Nintendo and Steam controllers | Native | `devices` plugged with a pretended controller |
| Auto HDR, DirectStorage on the graphics card, RTX features | Native in part | No HDR. DLSS works through Proton with NVIDIA's driver; untested |
| Cheat protection without a kernel driver | Native in part | Only where the maker allowed it. Fortnite's new Linux version asks for Secure Boot and a TPM; untested |

## Terminal and development

| Feature | Mark | Proof or reason |
|---|---|---|
| Bash, PowerShell and Command Prompt commands at one prompt | Native | `hundred` (50 Linux, 50 Windows, 11 mixed lines), `terminal` |
| `.sh`, `.ps1`, `.bat` and `.cmd` files | Native | `terminal` |
| Windows tools: `ipconfig`, `tasklist`, `netstat`, `robocopy`, `sc`, `net`, `reg`, `where`, `findstr`, … | Native | `hundred`; other options than the common ones may be missing |
| Commands that can't work say why and what to use instead | Native | `terminal` |
| PowerShell modules for Windows only (Active Directory, Exchange, Hyper-V) | VM | They need Windows |
| WSL, Docker, Podman, Git, compilers, SSH | Native | This is Linux; everything is one `app install` away |
| Visual Studio | VM | Visual Studio Code and JetBrains programs are in the App Store |
| Hyper-V, Windows Sandbox | Native, from the App Store | KVM is ready (`check` kvm); GNOME Boxes or virt-manager show the machines |
| Registry editor | Wine | Only for the Windows programs. MaxOS has no registry |
| Task Scheduler | Native | systemd timers in the terminal; there is no window for it |

## Network, sharing, working with others

| Feature | Mark | Proof or reason |
|---|---|---|
| Cable, Wi-Fi (WPA2, WPA3, hidden networks) | Native | `devices` wireless |
| Company Wi-Fi with user name (WPA Enterprise) | Native | in the detailed connection editor; untested |
| Mobile broadband, tethering with a phone | Native | untested |
| Mobile hotspot, airplane mode | Native | hotspot untested |
| VPN: WireGuard, OpenVPN | Native | import from a file; seen without a server |
| VPN: IKEv2, L2TP, SSTP, Cisco, Fortinet | Native, by hand | Debian has the plug-ins (`app install network-manager-strongswan`, …); untested |
| Remote Desktop to Windows computers | Native | `apps` remote, against a stand-in server; no real Windows was there |
| Remote terminal: SSH from and to this computer | Native | `devices` shared |
| Quick Assist, TeamViewer, AnyDesk | Native, from the App Store | RustDesk, AnyDesk; untested |
| Phone Link (messages, calls, photos) | Native, from the App Store | KDE Connect: notifications, files, clipboard, messages with Android; little with iPhones. Untested |
| Nearby sharing | Native, from the App Store | KDE Connect, LocalSend; not with Windows' own function |
| Showing the screen on a TV (Miracast, Chromecast) | Missing | GNOME Network Displays can do it for some devices; untested |
| Sharing the screen in video calls | Native | `devices` plugged; without the computer's sound |
| Company computers: domain, group policy, Intune, Entra ID | Not possible or by hand | Joining a domain works with Debian's `realmd` and `sssd` (untested). Policies and Intune are Windows' own |

## Devices and drivers

| Feature | Mark | Proof or reason |
|---|---|---|
| Graphics: Intel and AMD | Native | built into the kernel and Mesa; real cards untested |
| Processors from the first 64-bit ones on | Native | `drivers` old: an imitated Opteron of 2003 runs PowerShell, Firefox, videos, 32-bit and 64-bit Windows programs |
| 2 GB of memory, 20 GB of storage | Native | `run` small, `drivers` weak: with a browser and four pages open, most things answer within 0.1 seconds; Files needs about 0.2, at worst 0.8 |
| Sound, headsets, output for each program | Native | `check` sound, `devices` plugged, `desktop` noise |
| Dolby Atmos, makers' sound effects | Not possible | They belong to the Windows drivers. Easy Effects from the App Store does something similar |
| Bluetooth: pairing, sound, controllers | Native | `devices` bluetooth |
| Printers set themselves up | Native | `devices` wireless, `check` printing |
| Printers that only have a Windows driver | Not possible | |
| Scanners | Native, on demand | Settings offers the scan program; untested with a scanner |
| Cameras, also those of newer Intel laptops | Native | `devices` plugged; the Intel ones untested |
| Windows Studio Effects, camera effects | Missing | |
| Phones and cameras by USB (pictures and files) | Native | `devices` plugged |
| USB drives, SD cards, Thunderbolt | Native | `devices` plugged; Thunderbolt untested |
| Touch screen: tapping, swiping, long press as right click, on-screen keyboard | Native | `devices` tablet, a computer without a keyboard: signing in, menus, scrolling, writing. The keyboard opens with a tap into a text when no real one is there, and has a button in the taskbar. Windows programs need that button, and the question for an encrypted disk needs a real keyboard |
| Drawing tablets and pens | Native | untested |
| Laptop: battery, lid, sleep, battery saver, charging notice | Native | `devices` power, empty |
| Charge limit for the battery | Missing | |
| Smart cards | Native, by hand | `app install pcscd opensc`; untested |
| Location | Missing | Night light works with times |
| Updates of the BIOS and of devices | Native | `update` firmware; for makers in the free firmware service. Beside a drive with BitLocker, MaxOS leaves the computer's own firmware and the Secure Boot lists to Windows, which would otherwise ask for its recovery key |

## Settings, accessibility, security

| Feature | Mark | Proof or reason |
|---|---|---|
| Settings in one place, with search | Native | seen, 33 pages |
| Task Manager with processes, speed, services; start-up programs in Settings | Native | `desktop` tools; seen |
| Device Manager, Event Viewer | Native in part | Settings › Drivers and `maxos-drivers`; the log only in the terminal (`journalctl`) |
| Accounts, administrators, own pictures, automatic sign-in | Native | `desktop` people; seen |
| Microsoft account | Not there on purpose | |
| Parental controls, screen time | Missing | |
| Screen reader | Native | Orca, `check` speech. How well it reads MaxOS's own windows is untested by somebody who needs it |
| Magnifier, high contrast, larger text, less motion, sticky keys, on-screen keyboard | Native | `desktop` tools, typing; seen |
| Color filters, voice typing, voice control, live captions, eye control | Missing | |
| Keyboards of all languages | Native | `desktop` typing |
| Typing Chinese, Japanese, Korean | Missing | Fonts are there. Debian's `fcitx5` can be installed, but is untested |
| Spelling while typing | Native in part | In Firefox and programs that bring it; English only until another language is installed |
| Firewall | Native | `check` security, `devices` shared |
| Virus scanner (Defender) | Missing | Programs come from signed sources, AppArmor limits them, and MaxOS asks before it runs a downloaded Windows program. ClamAV is in the App Store. Windows programs can read your files like any other program |
| Encryption of the disk, Secure Boot, protected kernel | Native | `run` encrypted, secureboot, `check` security |
| Core isolation, Credential Guard | Not possible | Built on Windows' own hypervisor. Linux protects itself in other ways |
| Passkeys and security keys | Native in part | USB keys in the browser; untested. Passkeys on this computer itself: with a password manager |
| Finding a lost computer | Missing | It would need an account and a server |
| Usage data, advertising | Not there on purpose | the traffic of a resting system was recorded: only time and names in the own network |

## What Linux desktops have

| Feature | Mark | Proof or reason |
|---|---|---|
| All programs of Debian 13, with its security updates | Native | `check` packages, install, updates |
| Wayland and X11 programs | Native | seen |
| Flatpak permissions, portals for files, camera, screen, wallpaper | Native | `devices` plugged; seen |
| systemd, AppArmor, firewall rules, cron | Native | `check` services, security; `cron` is one install away |
| Btrfs with compression and snapshots, LUKS, LVM, software RAID | Native | `run`; RAID untested |
| ZFS | Native, by hand | Debian's `zfs-dkms`; untested, and with Secure Boot it needs an own key |
| Own kernel modules (DKMS) | Native | tested with NVIDIA's driver; updates build them before they are installed |
| Other desktops (GNOME, KDE) beside MaxOS | Missing | They can be installed, but the sign-in screen only starts MaxOS |
| Extensions of GNOME and KDE, widgets for the panel | Not possible | They belong to those desktops |
| Tiling with the keyboard | Native in part | Snapping with Win and arrows; no automatic tiling |
| Themes for GTK and Qt | Native | MaxOS's theme colors programs of both; foreign themes are not supported |
| Middle-click paste, compose key, focus follows the pointer, window always on top | Native | seen |
| 32-bit Linux programs | Not possible in the base system | MaxOS is 64-bit only. Flatpak programs bring their own 32-bit parts, as Steam does |
| Other processors (ARM) | Missing | MaxOS is built for x86-64 |
