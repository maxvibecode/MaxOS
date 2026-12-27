# SPDX-License-Identifier: GPL-3.0-or-later
Section=x11
Architecture=amd64
Depends='${shlibs:Depends}, maxos-wm, maxos-desktop, greetd, dbus-user-session, xdg-desktop-portal, maxos-portal, xdg-desktop-portal-lxqt, gnome-keyring, xdg-user-dirs, systemd, libpam-gnome-keyring'
Description="MaxOS desktop session
 Finds out what the computer can do, starts the sign-in screen and the desktop."

build() {
	mkdir -p out
	cc -O2 -Wall -Wextra -fstack-protector-strong -o out/maxos-gpu src/gpu.c $(pkg-config --cflags --libs egl glesv2 gbm)
	cc -O2 -Wall -Wextra -fstack-protector-strong -o out/maxos-tray src/tray.c $(pkg-config --cflags --libs xcb xcb-composite xcb-damage xcb-xfixes libsystemd)
}

install_files() {
	install -Dm755 out/maxos-gpu "$DEST/usr/lib/maxos/maxos-gpu"
	install -Dm755 out/maxos-tray "$DEST/usr/lib/maxos/maxos-tray"
	cd files
	install -Dm755 maxos-session "$DEST/usr/bin/maxos-session"
	install -Dm755 session-start "$DEST/usr/lib/maxos/session-start"
	install -Dm755 greeter-session "$DEST/usr/lib/maxos/greeter-session"
	install -Dm755 greetd-config "$DEST/usr/lib/maxos/greetd-config"
	install -Dm755 switch-person "$DEST/usr/lib/maxos/switch-person"
	install -Dm755 hardware "$DEST/usr/lib/maxos/hardware"
	install -Dm755 choose-profile "$DEST/usr/lib/maxos/choose-profile"
	install -Dm644 maxos-hardware.service "$DEST/usr/lib/systemd/system/maxos-hardware.service"
	install -Dm755 quit-splash "$DEST/usr/lib/maxos/quit-splash"
	install -Dm644 -t "$DEST/usr/lib/systemd/system" maxos-login.service maxos-login@.service maxos-switch.service
	install -Dm644 plymouth-quit.conf "$DEST/usr/lib/systemd/system/plymouth-quit.service.d/10-maxos.conf"
	install -Dm644 user-sessions.service "$DEST/etc/systemd/system/systemd-user-sessions.service"
	install -Dm644 maxos-session.target "$DEST/usr/lib/systemd/user/maxos-session.target"
	install -Dm644 maxos-shell.service "$DEST/usr/lib/systemd/user/maxos-shell.service"
	install -Dm644 maxos.desktop "$DEST/usr/share/wayland-sessions/maxos.desktop"
	install -Dm644 portals.conf "$DEST/usr/share/xdg-desktop-portal/maxos-portals.conf"
	install -Dm644 maxos.portal "$DEST/usr/share/xdg-desktop-portal/portals/maxos.portal"
	install -Dm644 pam-login "$DEST/etc/pam.d/maxos-login"
	install -Dm644 pam-greeter "$DEST/etc/pam.d/maxos-greeter"
	install -Dm644 login-env.conf "$DEST/usr/share/maxos/login-env.conf"
	install -Dm644 greeter-wm.xml "$DEST/usr/share/maxos/greeter/rc.xml"
	install -Dm644 tmpfiles.conf "$DEST/usr/lib/tmpfiles.d/maxos-session.conf"
	install -Dm644 wireplumber.conf "$DEST/usr/share/wireplumber/wireplumber.conf.d/10-maxos.conf"
	install -Dm644 wireplumber-service.conf "$DEST/usr/lib/systemd/user/wireplumber.service.d/10-maxos.conf"
	install -Dm644 firefox-cameras.js "$DEST/usr/share/maxos/firefox-cameras.js"
	mkdir -p "$DEST/etc/firefox-esr"
	ln -s /run/maxos/firefox.js "$DEST/etc/firefox-esr/maxos-cameras.js"
}
