#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Builds the USB Maker for other computers: one .exe for Windows and one program for
# Linux. The Linux one is built on Debian 12, so that it also runs on distributions with
# an older C library.
#   portable.sh OUTPUT
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$(mkdir -p "$1" && cd "$1" && pwd)
cache=/var/cache/maxos
export RUSTUP_HOME=$cache/rustup CARGO_HOME=$cache/cargo
work=${MAXOS_WORK:-/var/tmp/maxos-build}/usb-maker
mkdir -p "$work"
rsync -a --no-owner --no-group --delete --exclude target --exclude ui/fonts --exclude ui/pictures "$here/" "$work/source/"
bash "$here/pictures.sh" "$work/source"
. "$here/address.sh"
cd "$work/source"

( CARGO_TARGET_DIR=$work/windows cargo build --release --locked --target x86_64-pc-windows-gnu >"$work/windows.log" 2>&1 || { tail -40 "$work/windows.log" >&2; exit 1; } ) &

old=$cache/debian12
if [ ! -e "$old/usr/bin/gcc" ]; then
	mmdebstrap --quiet --variant=minbase --include=gcc,libc6-dev,pkg-config,libfontconfig-dev,ca-certificates bookworm "$old" https://deb.debian.org/debian
fi
mkdir -p "$old$cache" "$old/work" "$work/linux"
unshare --mount bash -c "
	mount --bind '$cache/rustup' '$old/mnt' && mount --bind '$work' '$old/work' && mkdir -p '$old/opt/cargo' && mount --bind '$cache/cargo' '$old/opt/cargo' && mount -t proc proc '$old/proc'
	cp /etc/resolv.conf '$old/etc/resolv.conf'
	exec chroot '$old' /usr/bin/env -i HOME=/root PATH=/opt/cargo/bin:/usr/bin:/bin RUSTUP_HOME=/mnt CARGO_HOME=/opt/cargo CARGO_TARGET_DIR=/work/linux MAXOS_MANIFEST_URL='$MAXOS_MANIFEST_URL' \
		bash -c 'cd /work/source && PATH=\$(ls -d /mnt/toolchains/1.101.0-*/bin):\$PATH && cargo build --release --locked --target x86_64-unknown-linux-gnu'
" >"$work/linux.log" 2>&1 || { tail -40 "$work/linux.log" >&2; exit 1; }
wait %1
install -m755 "$work/windows/x86_64-pc-windows-gnu/release/maxos-usb-maker.exe" "$out/MaxOS-USB-Maker.exe"
install -m755 "$work/linux/x86_64-unknown-linux-gnu/release/maxos-usb-maker" "$out/MaxOS-USB-Maker-linux"
# For MaxOS itself, where it is not part of the system: app install FILE
cp "${MAXOS_WORK:-/var/tmp/maxos-build}"/repo/maxos-usb-maker_*_amd64.deb "$out/" 2>/dev/null || echo "(build the package maxos-usb-maker for the version for MaxOS)"
ls -la "$out"/*[uU][sS][bB]-[mM]aker*
