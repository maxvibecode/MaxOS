# MaxOS and Ubuntu, side by side

Measured on 27 December 2026 with `tests/compare.py`, both in the same virtual machine: 4 GB of memory, 4 processors, UEFI,
1920 x 1080, no 3D graphics card, no internet. Ubuntu is 26.04.1 LTS as its own installer sets it up. Every figure is the
median of several rounds (three, and two with the SSD). A lower figure is better, except for speeds. The better one is bold.

## Memory at rest

Two minutes after signing in, `free -m`, column "used".

| | MaxOS, Lite | MaxOS, Balanced | MaxOS, Full glass | Ubuntu 26.04 |
|---|---|---|---|---|
| Memory in use | **310 MB** | 400 MB | 396 MB | 1,013 MB |
| Limit set for MaxOS 1.0 | 400 MB | – | 600 MB | – |
| Processes | **23** | 24 | 24 | 109 |
| On the disk, without swap | **2.4 GB** | 2.4 GB | 2.4 GB | 10.8 GB |

MaxOS here is the build of the morning of 27 December. The nearly
finished ISOs of the same day were measured once more on their own (`tests/idle.py`, with an internet connection): 311, 417 and 410 MB at
12:14, and 316, 419 and 408 MB at 14:07, with 24 processes each. The final one of 15:19 differs only in one script of the App Store.

## Start

| | MaxOS, Lite | MaxOS, Full glass | Ubuntu 26.04 |
|---|---|---|---|
| Boot menu to sign-in screen | 3.9 s | **3.8 s** | 9.7 s |
| Password to finished desktop | **1.0 s** | 1.4 s | 2.5 s |
| Both together (limit for MaxOS 1.0: 10 s) | **4.9 s** | 5.2 s | 12.1 s |

## Opening programs

Until the window is finished on the screen, each system with the program it brings along. "First time" is with nothing in memory.

| | MaxOS, Lite | MaxOS, Full glass | Ubuntu 26.04 |
|---|---|---|---|
| Files, first time / again | **0.8 / 0.3 s** | 1.3 / 0.5 s | 1.1 / 0.4 s |
| Terminal | **0.6 / 0.4 s** | 0.8 / 0.6 s | 1.1 / 0.9 s |
| Text editor | **0.6 / 0.4 s** | 0.7 / 0.5 s | 1.0 / 0.7 s |
| Calculator | **0.5 / 0.4 s** | 0.7 / 0.5 s | 0.9 / 0.8 s |
| Settings | **0.5 / 0.4 s** | 0.8 / 0.7 s | 1.2 / 0.7 s |
| Firefox | 1.8 / **1.1 s** | **1.7 / 1.1 s** | 3.3 / 1.7 s |

MaxOS has Firefox ESR 153 as a Debian package, Ubuntu the current Firefox as a snap.

Files with full glass is the one case where Ubuntu is faster. The processor draws the glass here, because this machine has no graphics card.

## Drive

| | SSD, 550 MB/s: MaxOS | SSD, 550 MB/s: Ubuntu | No limit: MaxOS | No limit: Ubuntu |
|---|---|---|---|---|
| Read one large file | 554 MB/s | 557 MB/s | 20.3 GB/s | 19.9 GB/s |
| Write one large file | 546 MB/s | 543 MB/s | 1.3 GB/s | **6.5 GB/s** |
| Read small pieces, many at once | 55,900 per s | 55,000 per s | 56,600 per s | 54,600 per s |
| Write small pieces, many at once | 33,300 per s | **50,000 per s** | 34,600 per s | **51,400 per s** |
| Read small pieces, one by one | 6,500 per s | **8,200 per s** | 6,200 per s | **8,000 per s** |
| Unpack an archive with 1,500 files | **1.0 s** | 1.2 s | 0.8 s | **0.4 s** |
| Read all these files | 0.5 s | 0.5 s | 0.6 s | **0.3 s** |
| Copy the folder | **0.1 s** | 1.3 s | **0.1 s** | 0.7 s |

**Ubuntu's file system does less, so it is faster with small random writes, and with large ones on very fast drives.** "No limit" means that
the virtual drive is this computer's memory, much faster than any real one. MaxOS uses Btrfs: it keeps a checksum of everything, takes about
half the space through compression, copies folders without writing them again, and makes it possible to undo an update from the boot menu.
Ubuntu's ext4 does none of that. With the speed of a usual SSD, everyday work with files is as fast or faster on MaxOS.

## Not compared

- **Windows 11:** needs an ISO from the owner of the project. `tests/compare.py` has no part for it yet.
- **Real computers and graphics cards:** everything here ran in a virtual machine.

## Measure again

In the build environment, as root, while nobody uses the computer (about 80 minutes, 25 of them for installing Ubuntu):

```
python3 tests/compare.py prepare ubuntu ubuntu-26.04.1-desktop-amd64.iso ubuntu.qcow2
python3 tests/compare.py prepare maxos out/MaxOS-1.0.0-amd64.iso maxos.qcow2
python3 tests/compare.py memory maxos-lite=maxos.qcow2 maxos-balanced=maxos.qcow2 maxos-full=maxos.qcow2 ubuntu=ubuntu.qcow2
python3 tests/compare.py speed maxos-lite=maxos.qcow2 maxos-full=maxos.qcow2 ubuntu=ubuntu.qcow2
python3 tests/compare.py speed --drive 550 --rounds 2 maxos-lite=maxos.qcow2 maxos-full=maxos.qcow2 ubuntu=ubuntu.qcow2
```
