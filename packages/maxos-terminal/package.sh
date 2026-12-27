# SPDX-License-Identifier: GPL-3.0-or-later
# shares: packages/maxos-apps/files/maxos_paths.py
Section=shells
Depends='${shlibs:Depends}, bash (>= 5.2), bash (<< 5.3), python3, maxos-apps, maxos-tools, maxos-powershell, bash-completion, iproute2, traceroute, iputils-ping, bind9-dnsutils, cabextract, avahi-utils, less'
Description="The MaxOS terminal
 One prompt that takes Bash, PowerShell and Command Prompt lines and runs
 .sh, .ps1 and .bat files, with the Windows commands people know."

build() {
	gcc -shared -fPIC -O2 -Wall -D_GNU_SOURCE -DSHELL -I/usr/include/bash -I/usr/include/bash/include \
		-I/usr/include/bash/builtins -o maxsh.so src/maxsh.c
	bash test/routes.sh "$PWD/maxsh.so" "$PWD/files/windows.tsv"
	mkdir -p module && python3 files/powershell/make-module.py files/powershell/MaxOS module "$MAXOS_VERSION"
	SRC=$SRC python3 files/make-names.py packages.tsv names.txt
}

install_files() {
	local lib=$DEST/usr/lib/maxos share=$DEST/usr/share/maxos to=$DEST/opt/microsoft/powershell/7 name
	mkdir -p "$DEST/usr/bin" "$lib/maxcmd" "$lib/winbin" "$lib/powershell" "$share/terminal" "$share/shell" "$to/Modules/MaxOS"
	install -m755 files/maxsh files/win "$DEST/usr/bin/"
	install -m755 files/wincmd files/command-not-found maxsh.so "$lib/"
	install -m644 files/maxcmd/*.py "$lib/maxcmd/"
	install -m644 files/powershell/session.ps1 files/powershell/Session.psm1 "$lib/powershell/"
	install -m644 module/* "$to/Modules/MaxOS/"
	install -m644 files/powershell/profile.ps1 "$to/profile.ps1"
	install -m644 files/windows.tsv packages.tsv "$share/terminal/"
	install -m644 files/maxsh.bash "$share/shell/"
	while read -r name; do ln -s ../wincmd "$lib/winbin/$name"; done <names.txt
	install -Dm644 files/config/profile.sh "$DEST/etc/profile.d/maxos-terminal.sh"
	install -Dm440 files/config/sudoers "$DEST/etc/sudoers.d/maxos-terminal"
}
