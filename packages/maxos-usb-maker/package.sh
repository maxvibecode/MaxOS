# SPDX-License-Identifier: GPL-3.0-or-later
Section=admin
Architecture=amd64
Depends='${shlibs:Depends}, maxos-base, pkexec'
Description="MaxOS USB Maker
 Writes MaxOS to a USB drive, to try or install it on another computer. The same
 program for Windows and other Linux distributions is built by portable.sh."
# shares: packages/maxos-artwork release/distribution.conf

build() {
	export RUSTUP_HOME=/var/cache/maxos/rustup CARGO_HOME=/var/cache/maxos/cargo CARGO_TARGET_DIR=$WORK/usb-maker/native
	bash "$SRC/packages/maxos-usb-maker/pictures.sh" "$PWD"
	. "$SRC/packages/maxos-usb-maker/address.sh"
	CARGO_TARGET_DIR=$WORK/usb-maker/tests cargo test --locked # what it does with a drive that breaks or answers strangely, in memory
	cargo build --release --locked
}

install_files() {
	install -Dm755 "$WORK/usb-maker/native/release/maxos-usb-maker" "$DEST/usr/bin/maxos-usb-maker"
	install -Dm644 org.maxos.usb-maker.policy "$DEST/usr/share/polkit-1/actions/org.maxos.usb-maker.policy"
	install -Dm644 org.maxos.UsbMaker.desktop "$DEST/usr/share/applications/org.maxos.UsbMaker.desktop"
}
