# SPDX-License-Identifier: GPL-3.0-or-later
# shares: packages/maxos-wine
Section=otherosfs
Architecture=all
Depends="maxos-wine, maxos-hardware, maxos-apps, python3, file, unzip, libnotify-bin, desktop-file-utils, shared-mime-info"
Description="Windows programs as a part of MaxOS
 Double-click a setup file and the program appears in the Start menu, with its icon
 and its file types. Chooses the graphics layer that fits the graphics card."

build() {
	local engine=$BUILD/engine prefix=$BUILD/prefix
	mkdir -p "$engine" "$BUILD/home"
	dpkg-deb -x "$REPO"/maxos-wine_*.deb "$engine"
	export WINEPREFIX=$prefix HOME=$BUILD/home USER=maxosperson LOGNAME=maxosperson WINEDEBUG=-all DISPLAY= WAYLAND_DISPLAY= LANG=C.UTF-8
	export PATH=$engine/usr/bin:/usr/bin:/bin:/usr/sbin:/sbin
	timeout 300 wine wineboot -i
	timeout 60 wine reg import "$BUILD/files/template.reg"
	timeout 60 wine reg import "$BUILD/files/programs.reg"
	timeout 60 wineserver -w
	python3 files/template.py "$engine" "$prefix" "$BUILD/out"
	if tar -xOf out/template.tar system.reg user.reg userdef.reg | grep -i "maxos-build"; then echo "error: the template contains paths of the build"; exit 1; fi
	{ basename "$REPO"/maxos-wine_*.deb; sha256sum <"$REPO"/maxos-wine_*.deb; cat files/template.reg files/programs.reg | sha256sum; } | sha256sum | cut -c1-16 >"$BUILD/out/stamp"
	python3 test/files.py
}

install_files() {
	local lib=$DEST/usr/lib/maxos
	install -Dm644 -t "$DEST/usr/share/maxos/windows" out/template.tar out/files out/stamp files/programs.reg
	install -Dm755 -t "$DEST/usr/bin" files/maxos-wine files/maxos-winvm
	install -Dm644 -t "$DEST/usr/share/maxos/winvm" files/winvm/autounattend.xml files/winvm/first-start.ps1 files/winvm/programs.ps1
	install -Dm644 -t "$lib" files/maxos_windows.py files/maxos_pe.py
	install -Dm755 files/windows-icon "$lib/windows-icon"
	install -Dm644 files/windows.thumbnailer "$DEST/usr/share/thumbnailers/maxos-windows.thumbnailer"
	install -Dm644 files/binfmt.conf "$DEST/usr/lib/binfmt.d/maxos-windows.conf"
	install -Dm644 files/units/binfmt-mount.conf "$DEST/usr/lib/systemd/system/systemd-binfmt.service.d/maxos.conf"
	install -Dm644 -t "$DEST/usr/lib/systemd/user" files/units/maxos-windows-menu.path files/units/maxos-windows-menu.service
	mkdir -p "$DEST/usr/lib/systemd/user/default.target.wants"
	ln -s ../maxos-windows-menu.path "$DEST/usr/lib/systemd/user/default.target.wants/"
}
