# SPDX-License-Identifier: GPL-3.0-or-later
# shares: packages/maxos-wm/src/protocols
Section=x11
Depends='${shlibs:Depends}, maxos-wm, maxos-artwork, qml6-module-qtquick, qml6-module-qtquick-window, qml6-module-qtqml-workerscript, qt6-wayland, qt6-svg-plugins, layer-shell-qt, pipewire-bin, wireplumber, libglib2.0-bin, xdg-utils, dconf-cli, dconf-gsettings-backend, fonts-inter, fonts-jetbrains-mono, fonts-noto-color-emoji, polkitd, wf-recorder, wvkbd, wl-clipboard, bluez, network-manager, upower'
Provides="polkit-1-auth-agent"
Description="MaxOS desktop
 The taskbar, Start menu, Settings, Task Manager, Calculator, lock and sign-in
 screen and the other programs that make up the MaxOS desktop."

PROGRAMS="shell settings taskmanager calculator store installer welcome windows remote greeter dialog lock screenshot share"

build() {
	cmake -S src -B out -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr -DCMAKE_INSTALL_LIBEXECDIR=libexec \
		-DCMAKE_CXX_FLAGS="-O2 -fstack-protector-strong -D_FORTIFY_SOURCE=3 -fvisibility=hidden -ffunction-sections -fdata-sections" \
		-DCMAKE_EXE_LINKER_FLAGS="-Wl,--gc-sections -Wl,-z,relro,-z,now -Wl,--as-needed" \
		-DMAXOS_SHELL_PROTOCOL="$SRC/packages/maxos-wm/src/protocols/maxos-shell-v1.xml"
	ninja -C out
	python3 emoji.py /usr/share/unicode/emoji/emoji-test.txt > out/emoji.txt
}

install_files() {
	local name
	DESTDIR=$DEST ninja -C out install
	mkdir -p "$DEST/usr/bin" "$DEST/usr/share/maxos" "$DEST/usr/share/applications" "$DEST/usr/share/themes"
	for name in $PROGRAMS; do
		ln -s ../libexec/maxos/maxos-desktop "$DEST/usr/bin/maxos-$name"
	done
	install -m644 src/data/settings.json out/emoji.txt "$DEST/usr/share/maxos/"
	cp -r src/data/themes "$DEST/usr/share/maxos/themes"
	install -m644 src/data/applications/*.desktop "$DEST/usr/share/applications/"
	install -Dm644 files/pam-lock "$DEST/etc/pam.d/maxos-lock"
	mkdir -p "$DEST/usr/share/xkeyboard-config.d"
	cp -r files/keyboard "$DEST/usr/share/xkeyboard-config.d/maxos"

	# The window manager settings of a new user, written by the desktop itself
	MAXOS_PROFILE=full MAXOS_DATA_DIR=$PWD/src/data HOME=$PWD/out/home "$DEST/usr/libexec/maxos/maxos-desktop" defaults "$PWD/out/defaults"
	cp -r out/defaults/wm "$DEST/usr/share/maxos/wm"
	cp -r out/defaults/themes/MaxOS "$DEST/usr/share/themes/MaxOS"
	MAXOS_PROFILE=lite MAXOS_DATA_DIR=$PWD/src/data HOME=$PWD/out/home "$DEST/usr/libexec/maxos/maxos-desktop" defaults "$PWD/out/lite"
	cp -r out/lite/wm "$DEST/usr/share/maxos/wm-lite"
	sed -i 's|<name>MaxOS</name>|<name>MaxOS-Lite</name>|' "$DEST/usr/share/maxos/wm-lite/rc.xml"
	cp -r out/lite/themes/MaxOS "$DEST/usr/share/themes/MaxOS-Lite"
}
