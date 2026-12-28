# How MaxOS keeps itself up to date

Somebody installs MaxOS once. After that the computer looks for updates, downloads and checks them, installs them and undoes them when they don't work, without anybody doing anything. Nobody has to run a server for that either: Debian, Flathub, the makers of the drivers and GitHub provide everything.

## Where everything comes from

| What | Source | Signed by |
|---|---|---|
| Linux kernel, drivers, firmware files, libraries, system programs, security fixes | Debian: `stable`, `security`, `updates` and `backports` | Debian |
| Graphics drivers for Intel and AMD (Mesa) | Debian `backports` | Debian |
| Graphics driver for NVIDIA, GeForce 1600 and newer | NVIDIA's own package archive | NVIDIA |
| Graphics driver for older cards, GeForce 750 to 1000 | NVIDIA's own package archive, but only the files in MaxOS's list (`nvidia-580.list`) | the key of MaxOS: the list has the SHA-256 checksum of every file |
| Desktop, window manager, tools, Wine, DXVK, VKD3D-Proton, PowerShell | MaxOS: the releases of its GitHub repository | the key of MaxOS |
| Apps from the App Store | Flathub, Debian, winget's list for Windows programs | the source of the app |
| Steam's Proton | Steam updates it itself | Valve |
| Firmware of the computer and its devices | LVFS, through `fwupd` | the maker of the device |

The computers read `https://github.com/OWNER/NAME/releases/latest/download/InRelease`, which is an ordinary signed apt repository. Nobody ever has to open that address.

## On the computer

`maxos-update.timer` starts `maxos-update automatic` four minutes after the start and then every 45 minutes. It looks at the servers once a day, and otherwise only finishes what is waiting.

1. **Look.** The lists of packages are loaded, and apt checks their signatures.
2. **Plan.** What would change? Packages that everybody is kept from at the moment, and those that did not work on this computer, are left out together with what depends on them.
3. **Download** in the background, slower than the line could, and never on a metered connection, on battery or while a game runs. A game is a full-screen window of a program from the Games category, a Windows program or a Steam game; everything stands still until 20 seconds after it. Interrupted downloads go on where they were. The checksums come from the signed lists.
4. **Prepare a copy.** Btrfs makes a copy of the system in a moment. The updates are installed there, by a process that only gets what nobody else needs. The running system does not change.
5. **Check the copy:** no broken or half-installed package, all important programs start, the boot files fit, and a rehearsal: the new window manager and desktop start invisibly and have to draw a picture.
6. **Restart**, when somebody restarts or shuts down anyway, or when nobody is signed in. If Settings allows it, also at night between two and five when somebody is signed in but has not used the computer for an hour. A program that must not be interrupted, such as one that burns a disc, keeps the restart away. Before the system starts, the copy takes the place of the old one in a single step. New personal settings, accounts, networks and apps from the meantime are carried over.
7. **Trial.** Only when the desktop was really there for ten seconds, the update counts as installed. When the start fails in any way (the kernel does not load, the screen stays black, the desktop closes), the computer goes back to the version before by itself. It then leaves out the part that was probably to blame, and installs the rest. Only that one version is left out: as soon as there is a newer one, it is tried. When the same part fails again, everything new of it waits for 14 days.

When the list of Debian's sources is missing or damaged, for example after a power cut or a wrong hand in the terminal, the update service puts it back before it looks for updates. Somebody's own sources, and mirrors of Debian, stay as they are.

A driver from NVIDIA or Broadcom is built for the kernel that is there. When only a newer kernel has what it needs, and that kernel did not work on this computer, the driver waits for it.

**When the engine itself has a fault**, systemd starts `update-repair` after each crash. After the second one it puts the notes of the engine aside, in case they are the reason, and after every fourth it fetches the repaired version of `maxos-tools` with plain `apt-get`. So a mistake in one version can't stop the updates for good.

A disk without snapshots (set up by hand with ext4) gets the updates straight into the running system. When the power goes off in the middle, the next start finishes the installation. A power cut while the lists of packages are written can leave empty lists behind; these are noticed and loaded again.

Apps, Flatpaks and firmware don't need a restart. They are updated beside it, once a day. If the computer has a drive with
BitLocker, its own firmware and the Secure Boot lists stay as they are, because Windows would ask for the recovery key after
such a change; Windows brings them itself.

**Files:** `/var/lib/maxos/updates` (state, history, logs), `/etc/maxos/update.conf` (settings). **By hand:** Settings > Updates, or `maxos-update` in the terminal.

| Program | Task |
|---|---|
| `maxos-update` | the engine: when, what, and what to do when it fails |
| `update-work` | plan, download, install and check (python-apt) |
| `update-inside` | runs something inside the copy |
| `update-rehearse` | starts the new desktop invisibly |
| `update-switch` | exchanges the systems, in the initramfs |
| `grub-01_maxos`, `grub-10_maxos` | the boot menu that goes back by itself |
| `update-sources` | writes where MaxOS's packages come from |
| `update-repair` | gets a repaired engine when the engine crashes again and again |

## On GitHub's machines

`.github/workflows` starts the scripts in `tools/`. They run the same on any other Linux.

**Build** (every day, and after every change of the source)
- `pipeline.py look` asks Wine, DXVK, VKD3D-Proton, labwc, PowerShell and the others for new finished versions that are at least five days old, and checks their signatures. When something is new, or the source has changed, it makes the next version.
- NVIDIA's driver for older cards is looked up in the same way. apt no longer accepts the key of that archive, because it was certified with SHA-1, and MaxOS makes no exception to that rule. Instead, `upstream.py` checks the archive's own signature and writes the checksums of all files into `nvidia-580.list`, which reaches the computers inside a signed package.
- Changed packages are built, and the others are taken from the last release.
- `ci.sh install`, `update`, `last` and `measure` install the ISO in eleven ways, break updates on purpose, update the last published version, and measure memory and start. When MaxOS needs clearly more memory or time than the last version, it is not published.
- It is signed and goes into the testing channel. The versions, notes and measurements go back into the source.

**Watch** (every day)
- A computer with the last published ISO takes everything that Debian and MaxOS offer today, in both channels. Its clock is two days ahead, so that it also meets what is only held back until then, before anybody else does.
- It also asks whether NVIDIA's drivers for newer and older cards could still be installed today.
- When something does not work, that computer finds out which part is to blame by leaving it out. Everybody else is then kept from that version for two weeks (`release/holds.json`).
- What was in the testing channel for three days without trouble goes to everybody. Until then, newer parts from others wait, so that they don't start the three days anew. If a version still isn't with everybody after four days, they are taken, because one of them may be the cure.
- It also tells GitHub that the timed jobs are still needed. Otherwise they would stop after 60 days without a change.

**Next Debian** (every week)
- tries whether MaxOS builds on the next version of Debian.

All of this is free for a public repository. A file in a release may have up to 2 GB, and there is no limit for downloads.

## The first time

    tools/publish-setup.sh OWNER/NAME

It needs a GitHub account. It creates the public repository and the keys, gives GitHub the first key for the publishing step, and sends the source. The first ISO is on the page of the repository some hours later. The file with the keys must be kept safe: without it, nothing can be published for computers that have MaxOS already.

The account and the repository can get another name later. GitHub then leads the computers from the old address to the new one, and the next daily run puts the new address into MaxOS. This stops working if somebody else takes the old name before a computer has that update, so a new name is better chosen before many people use MaxOS.

## What still needs a person

Computers keep getting security fixes, kernels, drivers and apps without anybody, because these come from Debian, Flathub and the makers. Some things in the source of MaxOS can't be decided by a machine. GitHub then sends a mail, or opens an issue:

- **A new series of the window manager** (labwc, wlroots, SceneFX). MaxOS has its own changes for them, which have to be carried over. Until then it stays with the series it has.
- **A new version of Debian**, about every two years. See below.
- **A test that fails** without a known reason. Nothing is published until it passes.
- **Changes at GitHub.** The two actions that pass files between the steps may need a newer number after some years.

## The next Debian

Debian 13 gets security updates until about 2028, and after that from its long-term support until about 2030. Newer kernels and graphics drivers come from its backports, until about a year after Debian 14 is there. So there is a lot of time.

1. The workflow *Next Debian* says whether everything builds. Repair what does not.
2. In a branch, set `Debian=` in `release/distribution.conf` to the new name and `VERSION` to the next major version, such as `2.0.0`.
3. Put `{"version": "2.0", "major": 2, "debian": ["trixie", "forky"], "after": "2027-12-01"}` into `release/next.json`. Computers with MaxOS 1 go to MaxOS 2 by themselves from that day on, in the same way as with any other update: in a copy, with a trial start and a way back.
4. Publish the first builds with `publish.py --beside`, so that computers with MaxOS 1 still find theirs.

A major version may rename, drop and add packages: `image/packages.list` and `image/maxos-packages.list` say what the system consists of.

## Trying it

| Command | What it does |
|---|---|
| `tests/pipeline.py` | the pipeline with an imitation of GitHub, in under a minute |
| `tests/update.py ISO` | all kinds of updates in virtual machines |
| `tests/update.py ISO kernel-real` | Debian's real kernel update, there and back |
| `tests/update.py ISO apps firmware driver` | apps from all sources, firmware (a pretend device), and a graphics driver together with a new kernel |
| `tests/update.py ISO game night engine` | nothing happens while somebody plays, a restart at night only when nobody is there, and the engine repairs itself |
| `tools/upstream.py` | what is new at the makers; `--write` puts it into the source |
| `packages/maxos-tools/test/switch.py` | the exchange of the systems, with every kind of change in between |
