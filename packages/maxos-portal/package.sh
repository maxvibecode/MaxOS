# SPDX-License-Identifier: GPL-3.0-or-later
# sources: portal filewindow
Section=x11
Depends='${shlibs:Depends}, xdg-desktop-portal, pipewire, maxos-desktop, grim, slurp'
Provides="xdg-desktop-portal-wlr, xdg-desktop-portal-lxqt"
Conflicts="xdg-desktop-portal-wlr, xdg-desktop-portal-lxqt"
Replaces="xdg-desktop-portal-wlr, xdg-desktop-portal-lxqt"
Description="MaxOS screen sharing and file windows
 Lets video calls and recorders see a display or a single window, after the person
 has chosen it: a newer xdg-desktop-portal-wlr than the one in Debian, which can
 only share whole displays. And the window in which all programs open and save files:
 xdg-desktop-portal-lxqt, changed so that it stays with the program that asked for it."

build() {
	unpack portal src
	patch -d src -p1 -s <patches/portal-asker.patch
	meson setup out src --prefix=/usr --libexecdir=libexec --buildtype=release \
		-Dsd-bus-provider=libsystemd -Dsystemd=disabled -Dman-pages=disabled
	ninja -C out
	unpack filewindow window
	patch -d window -p1 -s <patches/files-window.patch
	cmake -S window -B windowout -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr -DCMAKE_INSTALL_LIBEXECDIR=libexec
	ninja -C windowout
}

install_files() {
	DESTDIR=$DEST ninja -C out install
	DESTDIR=$DEST ninja -C windowout install
	install -Dm644 files/file-window.desktop "$DEST/usr/share/applications/org.freedesktop.impl.portal.desktop.lxqt.desktop"
	rm "$DEST/usr/share/xdg-desktop-portal/lxqt-portals.conf"
	# Without the shell around it, which would stay in memory as well
	sed -i 's|^Exec=.*|Exec=/usr/bin/env QT_QPA_PLATFORMTHEME=lxqt /usr/libexec/xdg-desktop-portal-lxqt|' "$DEST/usr/share/dbus-1/services/org.freedesktop.impl.portal.desktop.lxqt.service"
	install -Dm644 files/screen.service "$DEST/usr/lib/systemd/user/xdg-desktop-portal-wlr.service"
	printf 'SystemdService=xdg-desktop-portal-wlr.service\n' >>"$DEST/usr/share/dbus-1/services/org.freedesktop.impl.portal.desktop.wlr.service"
	install -Dm644 files/screen.ini "$DEST/etc/xdg/xdg-desktop-portal-wlr/config"
	cat src/LICENSE window/LICENSE | install -Dm644 /dev/stdin "$DEST/usr/share/doc/maxos-portal/copyright"
}
