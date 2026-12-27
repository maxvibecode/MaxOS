# SPDX-License-Identifier: GPL-3.0-or-later
# sources: powershell
Section=shells
Depends='libc6, libgcc-s1, libstdc++6, libicu76, libssl3t64, zlib1g'
Provides='powershell'
Conflicts='powershell, powershell-lts'
Replaces='powershell, powershell-lts'
Description="PowerShell 7 for MaxOS
 The PowerShell of Microsoft for Linux, under the MIT license, unchanged."
NoStrip=yes # as it was published

build() {
	mkdir -p pwsh && tar -xzf "$(fetch powershell)" -C pwsh
}

install_files() {
	local to=$DEST/opt/microsoft/powershell/7
	mkdir -p "$to" "$DEST/usr/bin" "$DEST/usr/share/doc/maxos-powershell"
	cp -r pwsh/. "$to/"
	find "$to" -type f -exec chmod 644 {} +
	chmod 755 "$to/pwsh" "$to/createdump"
	ln -s /opt/microsoft/powershell/7/pwsh "$DEST/usr/bin/pwsh"
	cp pwsh/LICENSE.txt "$DEST/usr/share/doc/maxos-powershell/copyright"
	mv "$to/ThirdPartyNotices.txt" "$DEST/usr/share/doc/maxos-powershell/"
	# The log of the system keeps errors, not every line that somebody types
	printf '{ "LogLevel": "Error" }\n' >"$to/powershell.config.json"
}
