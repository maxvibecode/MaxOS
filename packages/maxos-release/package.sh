# SPDX-License-Identifier: GPL-3.0-or-later
# shares: image
Section=admin
Architecture=all
Depends="python3, base-files"
Replaces="maxos-base (<< 1.0.0+)"
Description="The version of MaxOS
 Says which version this is, what is new in it, what it consists of and where updates of
 MaxOS come from. Its entry in the list of packages tells computers about the newest version."

build() { python3 files/news.py "$SRC" "$MAXOS_RELEASE" "$MAXOS_VERSION" "${MAXOS_BUILD:-0}" "$MAXOS_CODENAME" out; }

install_files() {
	install -Dm644 out/os-release "$DEST/usr/lib/os-release"
	install -Dm644 out/release.json "$DEST/usr/share/maxos/release.json"
	install -Dm644 out/repository.json "$DEST/usr/share/maxos/repository.json"
	install -Dm644 out/system-packages "$DEST/usr/share/maxos/system-packages"
	if [ -s "$MAXOS_RELEASE/maxos.gpg" ]; then install -Dm644 "$MAXOS_RELEASE/maxos.gpg" "$DEST/usr/share/keyrings/maxos.gpg"; fi
}
