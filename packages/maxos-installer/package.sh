# SPDX-License-Identifier: GPL-3.0-or-later
Section=admin
Architecture=all
Depends="maxos-tools, maxos-desktop, python3, squashfs-tools, parted, gdisk, fdisk, dosfstools, e2fsprogs, btrfs-progs, cryptsetup-bin, ntfs-3g, os-prober, efibootmgr, util-linux, polkitd, pkexec"
Description="MaxOS installer
 Puts MaxOS on a disk: the engine behind the Install MaxOS app. It is part of the
 USB drive only and removes itself from the installed system."

build() { python3 -m py_compile files/maxos-install; }

install_files() {
	install -Dm755 files/maxos-install "$DEST/usr/bin/maxos-install"
}
