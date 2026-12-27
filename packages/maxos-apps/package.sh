# SPDX-License-Identifier: GPL-3.0-or-later
# sources: adwgtk3 uosc
# shares: packages/maxos-desktop/src/core
Section=x11
Depends='${shlibs:Depends}, maxos-desktop, python3, pcmanfm-qt, qterminal, featherpad, lximage-qt, lxqt-archiver, gnome-disk-utility, mpv, qt6-xdgdesktopportal-platformtheme, libglib2.0-bin, shared-mime-info'
Description="MaxOS apps and their look
 Files, Terminal, Text Editor, Photos, Media Player and Archives set up for MaxOS,
 and the styles that make other Qt and GTK programs fit in."

build() {
	cmake -S qt -B out -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr \
		-DDESKTOP="$SRC/packages/maxos-desktop/src" -DPLUGINS=/usr/lib/x86_64-linux-gnu/qt6/plugins
	ninja -C out
	mkdir -p gtk && tar -xf "$(fetch adwgtk3)" -C gtk
	mkdir -p uosc && unpack uosc "$PWD/uosc"
}

install_files() {
	local name to
	DESTDIR=$DEST ninja -C out install
	mkdir -p "$DEST/usr/bin" "$DEST/usr/lib/maxos" "$DEST/usr/share/themes" "$DEST/usr/share/applications"
	install -m755 files/maxos-open files/maxos-files files/maxos-terminal files/maxos-player "$DEST/usr/bin/"
	install -m755 files/stay "$DEST/usr/lib/maxos/stay"
	install -m755 files/maxos_paths.py "$DEST/usr/lib/maxos/maxos_paths.py"
	install -m644 files/applications/*.desktop "$DEST/usr/share/applications/"
	install -Dm644 -t "$DEST/usr/share/file-manager/actions" files/actions/*.desktop
	install -Dm644 -t "$DEST/usr/share/dbus-1/services" files/org.freedesktop.FileManager1.service
	install -Dm644 files/config/mimeapps.list "$DEST/usr/share/applications/maxos-mimeapps.list"
	install -Dm644 files/mime.xml "$DEST/usr/share/mime/packages/maxos.xml"

	install -Dm644 files/config/pcmanfm.conf "$DEST/etc/xdg/pcmanfm-qt/default/settings.conf"
	install -Dm644 files/config/qterminal.ini "$DEST/etc/xdg/qterminal.org/qterminal.ini"
	install -Dm644 files/config/featherpad.conf "$DEST/etc/xdg/featherpad/fp.conf"
	install -Dm644 files/config/mpv.conf "$DEST/usr/share/maxos/mpv.conf"
	install -Dm644 files/config/firefox.json "$DEST/etc/firefox/policies/policies.json"
	install -Dm644 files/config/firefox.js "$DEST/etc/firefox-esr/maxos.js"

	# The player's controls: only the scripts, without the helper program for downloads
	mkdir -p "$DEST/etc/mpv/scripts" "$DEST/etc/mpv/script-opts"
	cp -r uosc/scripts/uosc "$DEST/etc/mpv/scripts/uosc"
	rm -rf "$DEST/etc/mpv/scripts/uosc/bin"
	cp -r uosc/fonts "$DEST/etc/mpv/fonts"
	install -Dm644 files/config/uosc.conf "$DEST/etc/mpv/script-opts/uosc.conf"

	cp -r gtk/adw-gtk3 gtk/adw-gtk3-dark "$DEST/usr/share/themes/"
	install -Dm644 files/copyright "$DEST/usr/share/doc/maxos-apps/copyright"

	# Programs that MaxOS shows under its own name stay out of the menus
	to=$DEST/usr/share/maxos/overrides/applications
	mkdir -p "$to"
	while read -r name; do
		if [ -n "$name" ]; then printf '[Desktop Entry]\nType=Application\nName=%s\nExec=true\nHidden=true\n' "$name" >"$to/$name.desktop"; fi
	done <files/config/hidden
}
