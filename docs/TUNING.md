# Performance changes and their measurements

A change stays in MaxOS only while the numbers here show that it helps. Memory is the "used" column of
`free -m` in a 4 GB virtual machine (4 CPUs, virtio graphics without 3D). None of these changes switches off
a security protection. The report of the big clean-up is in [LEAN.md](LEAN.md).

## Memory

| Change | Before | After | Where |
|---|---|---|---|
| `vm.min_free_kbytes` 67584 → 16384. The kernel raises this reserve at boot when huge pages are enabled. Huge pages stay on. | 548 MB used | 407 MB used | maxos-base, sysctl |
| Load KVM and the SMB server module only when they are used. The first program that opens `/dev/kvm` loads it by itself, in 0.13 s and without special rights. | 387 MB used | 369 MB used | maxos-base, modprobe |
| Sign-in screen without the sound system | 385 MB used | 365 MB used | maxos-session |
| `apparmor.export_binary=0`: no second copy of every AppArmor profile in kernel memory. The rules stay in force. | 71.2 MB unreclaimable kernel memory | 65.0 MB | maxos-tools, boot menu |
| Window manager gives its working buffers back when nothing is drawn (Full) | 517 MB used | 464 MB used | maxos-wm, `rest.c` and the two "rest" patches |
| Wallpaper as a surface of its own, read from a cached file, instead of three copies in memory | 383 MB (Lite), 464 MB (Full) | 362 MB, 436 MB | maxos-desktop, `Backdrop` |
| Panels are made when they are opened, freed memory goes back to the system | 362 MB (Lite), 436 MB (Full) | 351 MB, 419 MB | maxos-desktop, `Late.qml`; maxos-wm |
| Panels are thrown away 30 s after their last use, with their compiled parts. Own memory of the desktop program after every panel was open once. | 29.6 MB | 24.1 MB | maxos-desktop, `panel.cpp` |

The memory rows of the last five changes were measured one after the other with only that program exchanged, 25 to
45 s after signing in. The official numbers, two minutes after signing in, are in LEAN.md.

## Starting and signing in

| Change | Before | After | Where |
|---|---|---|---|
| Small start image (initrd) with a fixed list of drivers | 218.9 MB; kernel and services 11.07 s | 49.6 MB; 4.8 to 5.7 s | maxos-base, initramfs |
| Window manager start to session: font cache prepared, fewer programs at sign-in | 3.1 s | 1.3 s | image, maxos-session |
| Password accepted to desktop | more than 5 s | about 1 s | maxos-session |
| Library cache prepared in the image | `ldconfig` 3.8 s at the first start | 0 s | image |
| First Windows program of a person: folder from a template instead of a new Wine folder | about 20 s, 339 MB | 0.7 s, 9.7 MB | maxos-wineapps |
| First Windows program after a pause: the colors of the theme are only imported when they changed, and nothing waits for Wine's services any more | 4.8 s, in a pipe 7.8 s | 0.7 s, in a pipe 0.7 s | maxos-wineapps |

## Processor

| Change | Before | After | Where |
|---|---|---|---|
| Audit rule `never,task` (what Fedora uses as well): the kernel no longer prepares an audit record for every system call that no rule asks for. Refusals by AppArmor are still logged. | `getppid` 181 ns, 1-byte read 313 ns, open and close 2.42 µs | 146 ns, 252 ns, 2.34 µs | maxos-base, `audit-rule.c` |
| `damon_stat.enabled=0`: no memory statistics that nobody reads | a kernel thread that wakes twice a second | gone | maxos-tools, boot menu |

## Disk

| Change | Before | After | Where |
|---|---|---|---|
| apt keeps one package cache instead of two and no downloaded packages | 46.6 MB more | 0 | maxos-base, apt.conf |
| The time service saves the clock every 30 minutes instead of every minute. It is still saved at every shutdown and after every answer from a time server. | about 550 KB written in every quiet minute | nothing | maxos-base, timesyncd.conf |
| Btrfs with light compression (`zstd:1`), 24,392 files of 995 MB | 1,048 MB on the disk. Reading them: 13.8 s from a slow drive (120 MB/s), 4.5 s from an SSD (550 MB/s). Unpacking them: 10.3 s and 2.7 s. | 570 MB on the disk. Reading: 10.2 s and 4.3 s. Unpacking: 10.3 s and 3.5 s. **Writing to a fast SSD gets slower**, that is the price. | installer |

`tests/settings.py` measures compression and the share for games again.

## Games

| Change | Before | After | Where |
|---|---|---|---|
| A game gets ten times the processor and drive share of another program while it is played. Measured with a program that has to draw 60 pictures a second while eight others want every processor, on a machine with two. | 12 of 839 pictures left out (5 to 14) | 1 (1 to 8); nothing else running: 0 | maxos-desktop, games.cpp |

## Tried and not kept

| Idea | Why not |
|---|---|
| An own `lsm=` list | no measurable gain |
| Leaving out AppArmor's empty profiles | gain too small for the risk |
| Smaller table for compressed memory (zram) | 15 MB less at rest, but computers with 2 to 4 GB could hold far less |
| `vm.swappiness=150` and `vm.page-cluster=0`, often advised for compressed memory | no difference beyond the spread. In a 2 GB machine that had to move out about 450 MB, reading files again took 0.31 to 0.44 s either way, and coming back to the first program 0.6 to 0.8 s. MaxOS had them until 27 December 2026. |
| `gamemode` | switches off the kernel's protection against split locks |
| Drawing Lite without the graphics card on every computer | slower than the card where there is one. Lite only does it without a usable card. |

