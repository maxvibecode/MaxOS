# MaxOS: status

Last updated: 29 December 2026, 01:10. Updated at every milestone, so that a new session can continue from here.

## Right now: MaxOS is online and updates itself

**Online since 28 December: 1.0.0 (build 20261228.16) for everybody, and 1.0.1 (build 20261228.22) in the testing channel.** The
workflow Watch gives 1.0.1 to everybody after three days. Checked from the public address: the signature, all packages, the ISO,
installations with Secure Boot and with BIOS, the USB Maker for Windows (practice mode, exact copy), and **the first real update
from one published version to the next**: a computer with 1.0.0 found 1.0.1 at GitHub, installed it by itself, and everything worked
after the restart (`ci.sh watch testing`). The nightly check now proves that for every version.
1.0.1 repairs three things: the installer warns when the drive to be erased holds the start files of a Windows on another drive; it
reads Btrfs drives again (Linux 7.3 refuses the option `nologreplay`), so a Linux on one is called by its name; and the App Store
shows last week's picks while Flathub's list for a new week is empty. It was also the first version in which only the changed
packages were built anew. That uncovered a mistake in the test `rehearsal`, which would have stopped every later version, and
two in the pipeline: seven packages counted as changed every day, because their fingerprint contained the folder of the source, and
every new version started the three days of testing anew. Together, nothing would ever have reached everybody. All are corrected, each
with a test. Because the build script changed, all 17 packages were built once more
(build 20261228.21). With it, GitHub says "nothing to build" as it should, and a computer with 1.0.0 updated itself to it.
**Not seen yet:** a run that the clock starts (Build daily at 03:23 UTC, Watch at 06:47 UTC), and 1.0.1 going to everybody.

**`out/MaxOS-1.0.0-amd64.iso` is the published ISO** (SHA-256 `f59e327c...`). The tests before publishing ran on the one built here on
27 December, 15:19. One command built everything from a
fresh checkout in a new environment at 14:07. After one correction in the App Store, the same command ran there once more and renewed
that package and the ISO.

What passed on which ISO of that day is listed in `docs/LEAN.md`, "Tested after the changes". Two results to know:

- `drivers.py weak` misses its limit narrowly (201 to 211 instead of 200 ms) while other programs run on the build computer.
  On the quiet computer the final ISO passed three times in a row (158 ms).
- `desktop.py switch` failed once and then passed three times. The typed password was refused, probably because the test types so fast.

An agent that had not built MaxOS tested the candidate of 09:36 and found 15 things. 13 are fixed. Two small ones stay: dates of
folders in some zip files, and technical addresses such as `trash:///` in Files. **There was no second independent test after that.**

Next:
1. **Does GitHub's clock start the timed jobs?** On 28 December it started neither Build (03:23 UTC) nor Watch (06:47 UTC), although
   both were switched on. Without it 1.0.1 does not reach everybody. Since 29 December, 09:02 UTC, both have four times a day
   (`pipeline.py due` keeps the long test to once a day). Look with `gh run list --event schedule`. If there is still nothing: touch the
   workflow files once more, then ask GitHub's support. Watch was started once by hand at 09:02 UTC (run 52487045239), its first run at
   GitHub: read its result. If all is well, 1.0.1 goes to everybody by itself on 1 January, UTC. How MaxOS got online:
   the owner said yes on 27 December, and the source went to the public repository `maxvibecode/MaxOS` with
   `tools/publish-setup.sh`, and GitHub builds it from there (`docs/UPDATES.md`). An ISO built before that day doesn't know the
   address and gets only Debian's updates. The key and the source are there. The first runs stopped at differences between GitHub's
   machines and this one, all corrected (`git log`). The run of 19:27 built everything, and its update tests
   found two real faults that only show on slow computers: after a power cut an update could be missing in the history (disks without
   snapshots), and the search for updates did not wait for the note about a failed start. Both are corrected. The run of 22:04 stopped at the
   last package, because gitlab.freedesktop.org sent wlroots packed in another format. Now a fixed release file is used, sources are
   loaded before anything is built, and built packages go from one run to the next (`kept` in `tools/ci.sh`).
   In the build environment (`export HOME=/root GH_REPO=maxvibecode/MaxOS`):
   - `bash /root/push.sh 'MESSAGE'` sends changes and follows the run; `gh run rerun RUN --failed` repeats only what failed.
   - `bash /root/online2.sh files`, then `install` and `updates` check what is online, like any user would get it;
     `bash /root/online3.sh` updates the stable version from the testing channel.
   Helper scripts are in `/root/*.sh` and `/root/helpers` of the build environment.
   - Still a good idea: a copy of all sources in a release named `sources`. `fetch()` in `build/lib.sh` already looks there, but
     nothing puts them there yet.
   - The owner's account got a new name that day (before: another one, still in the history). The daily run now adopts a new name by itself.
   - A run saves its own commit on `main` before it publishes. So nothing should be sent to `main` in that time, and
     **`.github/workflows` must not change while a run is about to publish**.
   - The whole pipeline can be rehearsed here in an empty Debian container before sending it. The tests need `MAXOS_SLOW=3` there as
     well, because GitHub's machines have it.
2. A first start on a real computer, from a real USB drive. **The first try on 28 December found a fault:** on the owner's real drive the
   USB Maker for Windows wrote everything and then stopped with "Incorrect function (os error 1)". Windows has no command that empties
   the cache of a whole drive, so it would probably have stopped on every drive. Practice mode writes to a file and never showed that.
   Now this answer doesn't count as a broken drive, everything is still read back, and Windows is told about the new partitions only
   after that. Tests in `write.rs`. With the repaired version all of MaxOS's partitions are on a second real drive;
   the owner has not said yet whether the last page appeared and whether a computer starts from it.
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
- The USB Maker for Windows is not signed. Since 28 December Microsoft Defender deletes the one of 1.0.0 as
  `Behavior:Win32/Persistence.A!ml`, a guess by a computer model. The repaired one of 1.0.1 is not flagged so far. The page of the stable
  version keeps the old one, which can't finish on a real drive anyway, until 1.0.1 is with everybody. Ways that last, both through the
  owner: a report to Microsoft (aka.ms/wdsi), and free signing for open source by the SignPath Foundation (signpath.org).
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
