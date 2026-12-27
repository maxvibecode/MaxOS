# SPDX-License-Identifier: GPL-3.0-or-later
Section=x11
Architecture=all
Depends="fonts-inter"
Provides="maxos-icon-theme"
Description="MaxOS icons, cursors, wallpapers, sounds and start screens
 Original artwork, drawn by the scripts in this package's source."

build() {
	mkdir -p out/wallpapers out/icons out/sounds
	python3 wallpapers.py out/wallpapers &
	python3 icons.py out/icons &
	python3 cursors.py out/icons &
	python3 sounds.py out/sounds/MaxOS &
	wait %1 && wait %2 && wait %3 && wait %4
	python3 boot.py out/boot out/wallpapers/aurora.jpg
}

install_files() {
	mkdir -p "$DEST/usr/share/icons" "$DEST/usr/share/sounds" "$DEST/usr/share/maxos" "$DEST/usr/share/plymouth/themes"
	cp -r out/icons/. "$DEST/usr/share/icons/"
	cp -r out/sounds/. "$DEST/usr/share/sounds/"
	cp -r out/wallpapers "$DEST/usr/share/maxos/wallpapers"
	cp -r out/boot/grub-theme out/boot/grub-theme-drawn "$DEST/usr/share/maxos/"
	cp -r out/boot/plymouth "$DEST/usr/share/plymouth/themes/maxos"
	install -Dm644 copyright "$DEST/usr/share/doc/maxos-artwork/copyright"
}
