# MaxOS: status

Last updated: 27 December 2026, 18:30. Updated at every milestone, so that a new session can continue from here.

## Right now: 1.0 is built, tested and on its way to GitHub

**The final ISO** is `out/MaxOS-1.0.0-amd64.iso` of 27 December, 15:19 (SHA-256 `972bb024...`). One command built everything from a
fresh checkout in a new environment at 14:07. After one correction in the App Store, the same command ran there once more and renewed
that package and the ISO.

What passed on which ISO of that day is listed in `docs/LEAN.md`, "Tested after the changes". Two results to know:

- `drivers.py weak` misses its limit narrowly (201 to 211 instead of 200 ms) while other programs run on the build computer.
  On the quiet computer the final ISO passed three times in a row (158 ms).
- `desktop.py switch` failed once and then passed three times. The typed password was refused, probably because the test types so fast.

An agent that had not built MaxOS tested the candidate of 09:36 and found 15 things. 13 are fixed. Two small ones stay: dates of
folders in some zip files, and technical addresses such as `trash:///` in Files. **There was no second independent test after that.**

Next:
1. **Publishing.** The owner said yes on 27 December. The source goes to the public repository `maxvibecode/MaxOS` with
   `tools/publish-setup.sh`, and GitHub builds it from there (`docs/UPDATES.md`). An ISO built before that day doesn't know the
   address and gets only Debian's updates. The key and the source are there. The first runs stopped at differences between GitHub's
   machines and this one, all corrected (`git log`). The run of 19:27 built everything, and its update tests
   found two real faults that only show on slow computers: after a power cut an update could be missing in the history (disks without
   snapshots), and the search for updates did not wait for the note about a failed start. Both are corrected. The run of 22:04 stopped at the
   last package, because gitlab.freedesktop.org sent wlroots packed in another format. Now a fixed release file is used, sources are
   loaded before anything is built, and built packages go from one run to the next (`kept` in `tools/ci.sh`).
   **Version 1.0.0-20261228.16 is online since 28 December, 05:22** (run 52246558951, all tests passed, for everybody).
   Checked from the public address: the signature, all 17 packages, the ISO, installations with Secure Boot and with BIOS, the USB
   Maker for Windows (practice mode, exact copy), and a computer that updated itself from Debian's servers and from GitHub. `out/` has
   the published ISO now. One check failed there: the App Store had no picks, because Flathub's list for a new week is empty at first.
   The store shows last week's then, and the check allows it. The next version also has two repairs of the installer: it warns when the
   drive to be erased holds the start files of a Windows on another drive, and it reads Btrfs drives again (Linux 7.3 refuses the
   option `nologreplay`), so a Linux on one is called by its name. The new scenario `two-drives` of `tests/run.py` covers both. It
   goes out first in the testing channel and after three days to everybody. In the build environment (`export HOME=/root GH_REPO=maxvibecode/MaxOS`):
   - `bash /root/run.sh RUN` follows a run; `gh run rerun RUN --failed` repeats only what failed.
   - `bash /root/online2.sh files`, then `install` and `updates` check what is online, like any user would get it.
   Helper scripts are in `/root/*.sh` and `/root/helpers` of the build environment.
   - Still a good idea: a copy of all sources in a release named `sources`. `fetch()` in `build/lib.sh` already looks there, but
     nothing puts them there yet.
   - The owner's account got a new name that day (before: another one, still in the history). The daily run now adopts a new name by itself.
   - A run saves its own commit on `main` before it publishes. So nothing should be sent to `main` in that time, and
     **`.github/workflows` must not change while a run is about to publish**.
   - The whole pipeline can be rehearsed here in an empty Debian container before sending it. The tests need `MAXOS_SLOW=3` there as
     well, because GitHub's machines have it.
2. A first start on a real computer, from a real USB drive.
3. The Windows machine with a real Windows, as soon as there is a Windows ISO.

`build.cmd try` opens the ISO in a window on Windows (`tests/try.sh`). Its virtual drive in `/var/tmp/maxos-build/try` belongs to the owner.

**Always test on a fresh installation**: a disk that was used for long hides faults of the first session.
**Read what a test printed, not only that it ended**: the general check had stopped halfway twice without anybody noticing.
While somebody plays or works on the build machine: builds on few processors (`taskset`), one VM at a time, no measurements for the record.

## Where things stand

| Milestone | State |
|---|---|
| M1 The ISO starts into the MaxOS desktop (BIOS, UEFI, Secure Boot) | works; tested independently |
| M2 Installing, encryption, beside Windows, going back after a bad update, USB Maker | works in VMs; tested independently |
| M3 One terminal for Bash, PowerShell and Command Prompt, one `app` command | works (50 of 50 Linux, 50 of 50 Windows, 17 of 17 mixed); tested independently |
| M4 Any hardware: detection, drivers, profiles | right for 68 made-up computers; NVIDIA's 580 driver installed, started and removed in a VM; no real card |
| M5 Windows apps with Wine, Windows VM | 16 real programs by double-click; the Windows machine is written but was never tried with a real Windows |
| M6 Games on every kind of computer | detection, drivers, choice of the DirectX layer and larger share for games tested in VMs in all three profiles; no real graphics card, no real game |
| M7 Speed comparison, PARITY.md, screenshots, last tests | done; what each test showed is in `docs/LEAN.md` |

## A core requirement: games on every kind of computer

Added by the owner on 26 December 2026. It applies to everything that is built from here on.

- MaxOS must play games on a wide range of hardware. It is **never tuned for one computer**, one processor or one
  graphics card, and that includes the computer it is developed on. No package is built with `-march`, `-mtune` or the
  like; the baseline stays x86-64-v1.
- It adapts by itself to AMD, NVIDIA and Intel graphics; older and newer x86-64 processors; low-end, mid-range and
  high-end computers; integrated and dedicated graphics; different amounts of RAM; older BIOS and modern UEFI systems.
- It detects the hardware and picks graphics drivers, gaming components, performance profile and compatibility settings.
- Lite, Balanced and Full work for games as well as for the desktop.
- Compatibility and security come first: nothing that helps a fast computer may break a weaker one.

How this is tested: a table of many made-up computers (graphics cards, processors, RAM, BIOS and UEFI) runs through the
detection and must give the right choice for each; DirectX runs in a VM on software Vulkan; one start on a processor
without any newer instructions. **Real graphics cards can't be tested on the build machine.**

## Not finished or not tested yet

- Terminal: Tab completion; `/etc/skel/.bashrc`; `app install` of a Flatpak up to its permission dialog at the prompt.
- Windows machine: `maxos-winvm make` through the window; everything with a real Windows.
- This computer can't be controlled from another one with a picture.
- Desktop: lid with a second display, attention marks with the glass window manager and several displays, recording with sound,
  slideshow, taskbar at the sides together with a maximized window.
- The question for the passphrase of an encrypted disk needs a real keyboard; the lock and sign-in screens have one on the screen.
- Rare fault: about 1 in 150 live starts ended at a sign-in screen without an account. Retries and a self-repair are written
  (`live-setup`, `greetd-config`), but the cause is unknown and the repair is not tested.
- MaxOS's own screens are in English only.
- Can't be tested here: real graphics cards, cameras of newer Intel laptops, writing a real USB drive from Windows, a real Windows.

All known gaps compared with Windows 11 and Linux desktops: [PARITY.md](PARITY.md).

## Bloat audit (requested by the owner on 26 December 2026)

Done and in the ISO. The report with the numbers before and after is `docs/LEAN.md`.

- "Before", two minutes after signing in, 4 GB VM (`/var/tmp/maxos-build/before/idle2/idle.json`, don't overwrite): Lite 374 MB,
  Balanced 513 MB, Full 514 MB; 31 processes; processor 0.004 to 0.013 % busy; 1137 packages; 2721 MB on disk; ISO 1759 MB.
- Now: Lite 311, Balanced 417, Full 410 MB; 24 processes; processor as before; 1123 packages; 2349 MB on disk; ISO 1516 MB.
- What was removed, starts on demand or got leaner, and the bugs found on the way: `docs/LEAN.md`; every measurement
  including the ideas that did not help: `docs/TUNING.md`.

## How to work on it

- Build machine: WSL distribution `MaxOS-Build` (Debian 13), stored in `.wsl/`. `build/setup-builder.sh` prepares any
  Debian 13 machine. Remove it with `wsl --unregister MaxOS-Build`.
- `build.sh all` builds everything. `build/mkpkg.sh NAME` builds one package, `build/image.sh refresh` puts changed
  packages into the existing image and writes a new ISO in about 30 s. A milestone ISO needs `build/image.sh all`.
- `tests/run.py ISO` runs the installation tests, `tests/start_often.py ISO` starts an ISO many times.
- `tests/dev.py` starts a VM and controls it (`start`, `do`, `push`, `pull`, `stop`), see its help.
- Packages are in `packages/`: `maxos-base` (settings), `-session` (sign-in, hardware profile), `-wm` (window manager,
  labwc + SceneFX), `-desktop` (all MaxOS apps in one Qt program), `-apps` (look of other apps, opening files), `-tools`
  (`app`, updates, restore points, boot menu), `-terminal` (Bash with the Windows commands), `-powershell` (Microsoft's
  MIT-licensed build), `-installer`, `-usb-maker`, `-live`, `-artwork`, `-wine`.
- Changing `VERSION`, `build/mkpkg.sh` or the Wine lines of `build/sources.list` builds Wine again (about 9 minutes; less with
  the compiler cache in `/var/cache/maxos/ccache`).
