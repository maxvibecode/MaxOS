# The big clean-up

An audit of the whole of MaxOS on 26 and 27 December 2026: what was in it for no reason, what runs for no reason, and
what it costs. Everything listed as removed or changed is in the ISO and was tested there. Rules: nothing the system
needs goes, no driver, no protection, no compatibility with Windows or Linux programs, and no service is switched off
only to look good in a measurement.

## Before and after

| | Lite before | Lite now | Balanced before | Balanced now | Full before | Full now |
|---|---|---|---|---|---|---|
| Memory in use | 380 MB | **311 MB** | 509 MB | **417 MB** | 506 MB | **410 MB** |
| Programs' own memory | 87 MB | **66 MB** | 179 MB | **146 MB** | 179 MB | **145 MB** |
| Processes (threads) | 31 (90) | **24 (56)** | 31 (98) | **24 (65)** | 31 (98) | **24 (66)** |
| Services, system + person | 15 + 8 | **12 + 6** | 15 + 8 | **12 + 6** | 15 + 8 | **12 + 6** |
| Timers | 9 | **7** | 9 | **7** | 9 | **7** |
| Processor busy | 0.004 % | 0.004 % | 0.004 % | 0.017 % | 0.008 % | 0.021 % |
| Task switches per second | 45.0 | 49.4 | 47.7 | 52.8 | 48.5 | 52.7 |
| Written to the disk per minute | 264 KB | 1360 KB | 360 KB | 1608 KB | 232 KB | 1636 KB |
| Kernel and services start | 4.9 s | **3.9 s** | 4.8 s | **4.0 s** | 5.2 s | **4.0 s** |
| Password to desktop | 1.9 s | 1.9 s | 2.7 s | **2.3 s** | 2.7 s | **2.3 s** |
| Packages | 1137 | **1123** | 1137 | **1123** | 1137 | **1123** |
| Installed system on the disk | 2721 MB | **2349 MB** | 2723 MB | **2352 MB** | 2723 MB | **2352 MB** |
| The ISO | 1,759 MB | **1,516 MB** | | | | |

What did not get better:

- **The processor** did practically nothing before, and does practically nothing now. Hundredths of a percent and a few task
  switches more or less mean nothing.
- **Writing to the disk** is higher in the measured minute. An answer of the time service falls into it, which costs about
  1 MB because of the way this file system stores a change. It comes rarely: the pauses between two answers double each
  time, from 32 seconds to over half an hour. Left alone for three minutes, the new system wrote 0, 72 and 1140 KB, the
  last one with such an answer.

How it was measured: `tests/idle.py` with the ISO from before and the new one. The same virtual machine each time (4 GB of
memory, 4 processors, UEFI, 1920 x 1080, no graphics card), two minutes after signing in, three machines at the same time.
"In use" is the column `used` of `free -m`. About 8 MB of it belong to the test itself (the channel to the virtual
machine), before and after. The processor figure and the switches are averages over one minute. Real computers with a
graphics card need less for the glass effects, because here the processor has to draw them.

The table is from the ISO of 12:14, measured while nothing else ran on the build computer. The one of 14:07 was measured
again while other programs were running there: 316, 419 and 408 MB, the same 24 processes and the same size on the disk. The final
one of 15:19 differs from it only in one script of the App Store and was not measured again.

## What was found, by category

| Category | What | What happened to it |
|---|---|---|
| Essential | Kernel, all drivers and firmware for PCs, network, sound, Bluetooth, printing, sign-in, updates, AppArmor, firewall, Secure Boot | Stays. Services that wait for something now start when it is there. |
| Optional | Scanner app, USB Maker, frame rate display, `git`, `htop`, `jq`, `strace`, `lshw`, `screen`, `pv`, `whois`, `hdparm`, `smartmontools`, `mtools`, `brightnessctl`, `playerctl` | Out of the image, one click or `app install NAME` away. Settings offers the scanner app and the frame rate display where they belong. |
| Redundant | A second hardware database, a second package cache, three copies of the wallpaper in memory, older versions of Wi-Fi and graphics firmware next to the ones in use, second designs of fonts, Debian's own update timers next to MaxOS's updates, a daily copy of the package list next to restore points, `cups-browsed` next to CUPS | Removed. |
| Unnecessary | Firmware for phones, routers and ARM boards, Vulkan drivers for phones and Apple computers, change logs, boot files for other media, developer files of .NET, texts of design programs, statistics of the kernel that nobody reads, advertising and experiments in Firefox | Removed or switched off. |

## Removed

**Packages (1137 to 1123):** git, git-man, liberror-perl, mangohud, libfmt10, libspdlog1.15, simple-scan,
libadwaita-1-0, libgusb2, strace, libunwind8, smartmontools, screen, lshw, jq, libjq1, libonig5, htop, mtools, whois,
cups-browsed, pv, hdparm, playerctl, libplayerctl2, brightnessctl, maxos-usb-maker.

**Added since, because something was missing (about 11 MB):** Remote Desktop's program (`freerdp3-x11`), support for the cameras
of newer laptops (libcamera), the update service's release data (`maxos-release`). `maxos-portal` replaces two packages of Debian.

**Files no computer with MaxOS can use** (`/etc/dpkg/dpkg.cfg.d/80maxos` keeps them out when packages are updated):
- 327 firmware files, 267 MB unpacked: Wi-Fi versions that the driver skips because a newer one is there, NVIDIA's
  version 535 next to 570, and chips that only exist on ARM and router boards. All 4225 drivers are still there, and so
  is every firmware file they ask for that was there before. The newest version of all 47 Intel Wi-Fi families stays.
- Vulkan drivers for Qualcomm and Apple chips. Every game loaded them at its start, only to find out that they don't fit.
- Change logs, notes for packagers, GRUB images for network and other boot media, texts for the GTK design programs.
- The serif design of the Chinese, Japanese and Korean font, the headline design of Inter, a second JetBrains Mono.
- Developer files of Wine Mono and the browser part of Wine Gecko: 264 to 208 MB. .NET programs and web pages inside
  Windows programs still work (tested with KeePass and a test page).

**Data that left the computer:** the system itself sent none, only the time is asked for. PowerShell and .NET report
nothing to Microsoft any more, wherever they are started. Firefox lost its experiments, advertising tiles, weather, stories
and the lookup of the region. Its protection against dangerous sites, its updates and those of add-ons stay on.

## Started when needed instead of always

| Service | Now starts |
|---|---|
| Drives (udisks), battery (UPower), power modes | when a program asks. On laptops and with a chosen power mode, the last one starts with the system, because it does its work by itself there. |
| Sound for older programs (`pipewire-pulse`) | with the first program that plays sound |
| Scanner server (`saned`) | only when someone shares a scanner. It had opened a network port on every computer. |
| Modem service | when there is a modem. **It never started before, so mobile internet could not work.** |
| Avahi, for finding printers | when something looks for printers. Before, the first search failed. |
| Services for network drives (`gvfsd`) | with the first network drive. Before, the desktop's window manager started them at every sign-in. |
| Firmware updates (`fwupd`) | when Settings asks or for the daily look; it no longer loads two drivers at every start. After the daily look it stayed in memory for hours with 26 MB. Now it ends. |
| Files, for "Show in folder" of other programs | with the request, and ends with its last window. Before, such a request did nothing when Files wasn't open. |

Debian's `apt-daily` timers are gone because MaxOS has its own update service. It now also fetches the list itself, and it
updates Flatpak apps on days without system updates as well.

## Made leaner

| Change | Before | After |
|---|---|---|
| The window manager gives its working buffers back when nothing on the screen moves (Full) | 517 MB in use | 464 MB |
| The wallpaper is a surface of its own, read from a cached file, instead of three copies in memory | 383 MB (Lite), 464 MB (Full) | 362 MB, 436 MB |
| Start menu, quick settings and the other panels are made when they are opened, and thrown away 30 seconds after their last use. Freed memory goes back to the system. | 362 MB (Lite), 436 MB (Full) | 351 MB, 419 MB |
| AppArmor keeps no second copy of its rules in memory. The rules stay in force. | 71.2 MB of fixed kernel memory | 65.0 MB |
| The kernel prepares no audit record for system calls that no rule asks for. What AppArmor refuses is still logged. | opening and closing a file 2.42 µs, reading a byte 313 ns | 2.34 µs, 252 ns |
| No memory statistics that nobody reads | a kernel thread that wakes twice a second | gone |
| The first Windows program after a pause no longer waits for Wine's services | 4.8 s | 0.7 s |
| One cache of the package lists instead of two | 46.6 MB on the disk | 0 |
| The time service saves the clock every 30 minutes instead of every minute | about 550 KB written in every quiet minute | nothing |

These rows were measured one after the other, each time with only that part exchanged and shortly after signing in, so
they differ from the official numbers above.

All measurements, also of ideas that did not help and were dropped, are in [TUNING.md](TUNING.md).

## Kept on purpose

| What | Size on the disk | Why |
|---|---|---|
| Firmware and drivers for every PC | about 390 MB | MaxOS has to run on any computer, also one that gets a new card |
| Wine with Mono and Gecko, DXVK, VKD3D-Proton | about 350 MB | Windows programs and games without internet. The older DXVK is for graphics cards without Vulkan 1.3. |
| PowerShell | 83 MB | Part of the one terminal for all three kinds of commands |
| Firefox | 122 MB | The one browser, which also shows PDF files |
| Fonts, languages | about 230 MB | Chinese, Japanese, Korean and many others must be readable right after installing |
| Speech and Orca, the screen reader | about 20 MB | Someone who can't see the screen can't install it first |
| Two libraries for neural networks | 25 MB | PipeWire's package needs them, and Debian doesn't build it without |
| Tools for LVM, XFS, NFS, RAID and encrypted drives | small | Drives from other Linux systems have to open |
| `rtkit`, name lookup in the local network, time, log, AppArmor, firewall, `fwupd` | about 25 MB of memory | Sound without gaps, finding Windows PCs, certificates, repairs and protection |
| Three portals | under 1 MB of memory | Flatpak apps need them for files, screenshots and printing; they only run while they work |

## Bugs that the audit found

Fixed along the way; most of them had nothing to do with size:

**Desktop**
- The blur picked up leftover pixels at the right and bottom edge of the screen. In Balanced, the blurred background kept the old wallpaper after a change, and a second display had none.
- With two displays, everything landed on one of them.
- Every selection list in Settings did nothing when it was clicked.
- Snapping with Win+arrow offered nothing for the other half of the screen, and the snap menu did not react to keys. Page Up and Page Down did nothing in Settings while the list on the left had the focus.
- Renaming an icon on the desktop never worked. Other Qt programs kept the old theme until they were restarted.
- The Accessibility page said that the screen reader isn't installed, although it is.
- The search listed `*.desktop` files.
- `app search` left out Debian's apps on a new system, and the store offered only the large Flathub version of an app there. It also
  showed no download size for Debian's apps until the first app was installed.
- A shortcut that was held for half a second acted 30 times a second: Alt+F4 closed every window. Now only what goes step by step repeats.
- **In the first session after installing, changes to windows, shortcuts, keyboard layouts and gestures only worked after signing in again.**
- Every list that the desktop saved (pinned apps, shortcuts) was lost. The switches for sticky keys and for messages on the lock screen did nothing.
- "Open" and "Save as" froze every Qt program for good. MaxOS's own sounds never played.
- The lock screen had no keyboard for the finger or mouse, so somebody with only a touch screen could lock themself out.

- Everything of one person closed before another could sign in. Now both stay signed in, and turning the computer off asks first.
- Pasting a file where it already is asked a question that led nowhere. Now it makes a copy, as on Windows. The search in Files looked neither into subfolders nor past capital letters.
- After changing from Lite to Full, windows were see-through and hard to read until the next sign-in.
- The Task Manager listed MaxOS's own programs among the system's processes. The clock on the lock screen ignored the 12-hour setting.
- The installer forgot name and password when somebody went back a page.

**Terminal**
- `type file`, `find /i "word"`, `sort /r` and `timeout /t 5` ran the Linux command of that name, which doesn't know these words.
- `sfc /scannow` reported missing files that MaxOS leaves out on purpose.

**Windows programs**
- Removing a Windows program from the Start menu or the App Store failed.
- Some Windows programs got no keyboard, about one start in six. Two faults in the window manager's library.
- The first Windows program after a pause started 4 seconds later than necessary.
- `notepad`, `regedit`, `msiexec` and `regsvr32` in the terminal started a second, separate Windows folder.
- Files outside the usual folders could not be opened with Windows programs. A Windows program could not be removed right after its installation.
- In setup programs made with WiX, Enter pressed a hidden "Repair" button. MPC-HC hung at its start, because a menu stayed locked.

**Network, sound, devices**
- The scanner server had opened a network port on every computer.
- The modem service never started, so mobile internet could not work. The first search for printers always failed.
- Flatpak apps were only updated when Debian had updates as well.
- KVM was not available to other programs, such as other virtual machine managers.
- Settings and the terminal promised folder sharing, SSH and remote control, but only opened ports with nothing behind them. The first two are real now, the third is gone.
- Remote Desktop waited forever when a computer's certificate had changed. Now it asks.

**Start and updates**
- A power cut while an app was installed blocked every later update and installation. Empty package lists after a power cut stayed empty for weeks.
- The boot menu waited forever after two interrupted starts, and a power cut could leave it half written.
- **With 32-bit UEFI and 4 GB of memory or more, six of ten starts crashed.** That is a fault of the kernel; MaxOS now avoids it.
- Beside a Windows with BitLocker, a firmware update would have made Windows ask for its recovery key.
- A damaged state file would have stopped all updates for good, and so would a deleted list of sources.
- NVIDIA's current driver, and the one for GeForce 750 to 1000, could not be installed any more. Removing the driver left 12 libraries behind.

**Building MaxOS**
- Programs that somebody installs later came without their documentation.
- The build ignored failures in the middle of a package, and did not work from a fresh checkout: certificates, a library in two versions, and an unfilled name in the package rules.

## Tested after the changes

Three ISOs were tested on 27 December, each installed afresh. They differ only in small things: the one of 14:07 has the switch
for shortcuts and two corrections more than the one of 12:14, and the final one of 15:19 has one correction in the App Store
more. "Final" in the table means that the test ran on the last one.

| What | Test | ISO | Result |
|---|---|---|---|
| Installing: BIOS, UEFI, Secure Boot, encryption, beside Windows, by hand, 2 GB of memory, 32-bit UEFI; refusing a hibernated or BitLocker-locked Windows | `tests/run.py` | final | 10 of 10 |
| The whole system on a fresh installation: drives, networks, printing, sound, apps from every source | `tests/check_guest.py --online` | final | 28 of 28 |
| Terminal: 50 Linux and 50 Windows commands, 17 that mix both, and 24 other checks | `packages/maxos-terminal/test` | final | all |
| App Store, app files from the web, removing Windows programs, Remote Desktop | `tests/apps.py` | final | 4 of 4 |
| Today's real updates from the real servers; memory and start time stay the same | `tests/update.py` watch | final | passed |
| Laptop, Wi-Fi, Bluetooth, printer, touch, camera, headset, USB drives, shared folders | `tests/devices.py` | 14:07 | 8 of 8 |
| Desktop: menus, windows, shortcuts, themes, several people, files, screenshots, volume | `tests/desktop.py` | 14:07 | 10 of 11, see below |
| The same in Full: menus, windows, virtual desktops | `tests/desktop.py --profile full` | 14:07 | 3 of 3 |
| Windows programs by double-click, with .msi, 32-bit and DirectX | `tests/windows.py` | 14:07 | 16 of 16 |
| A signed driver under Secure Boot; one of the first 64-bit processors | `tests/drivers.py` | 14:07 | 2 of 2 |
| Games in Lite, Balanced and Full | `tests/games.py` | 12:14 | 3 of 3 |
| Updates: power cuts, broken kernels and desktops, going back, the next major version, drivers, firmware | `tests/update.py` | 12:14 | 20 of 20 |
| 2 GB of memory, no graphics card and a browser open | `tests/drivers.py` weak | 15:19 | passed three times in a row, see below |

- **Desktop:** changing between two people failed once, because the password that the test typed was refused. It typed 25
  characters a second while the build computer was busy. Three repeats passed.
- **Weak computer:** on the quiet build computer the final ISO passed three times in a row. Files answered after 158 ms, everything
  else after 55 to 62 ms. With other programs running there, Files needed 201 to 211 ms, and the limit is 200. In one of those
  three runs a single scroll took 2.8 seconds.
- **The general check** had stopped halfway on the ISOs of 12:14 and 14:07, and that was noticed late. It was the check's own
  fault, and the complete run on the final ISO is the one that counts.
