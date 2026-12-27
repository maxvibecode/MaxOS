# SPDX-License-Identifier: GPL-3.0-or-later
Section=admin
Architecture=all
Depends="live-boot, live-boot-initramfs-tools, greetd, maxos-base"
Description="MaxOS live session
 Sets up the try-before-you-install session on the MaxOS USB drive. The
 installer removes this package from the installed system."

install_files() {
	cd files
	install -Dm755 live-setup "$DEST/usr/lib/maxos/live-setup"
	install -Dm644 maxos-live.service "$DEST/usr/lib/systemd/system/maxos-live.service"
	install -Dm644 live-polkit.rules "$DEST/usr/share/polkit-1/rules.d/49-maxos-live.rules"
}
