#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Prepares a machine, container or WSL distribution with Debian to build MaxOS. The version of
# Debian is in release/distribution.conf. Safe to run again: it only installs what is missing.
#   setup-builder.sh            everything
#   setup-builder.sh testing    only what the tests need
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8

[ "$(id -u)" = 0 ] || { echo "setup-builder.sh must run as root" >&2; exit 1; }
. /etc/os-release
codename=${MAXOS_CODENAME:-$(sed -n 's/^Debian=//p' "$(dirname "$0")/../release/distribution.conf" | tr -d '[:space:]')}
[ "${VERSION_CODENAME:-}" = "$codename" ] || {
	echo "MaxOS is built on Debian $codename; this is ${PRETTY_NAME:-unknown}." >&2
	exit 1
}

cat > /etc/apt/apt.conf.d/90maxos-builder <<'EOF'
APT::Install-Recommends "false";
APT::Install-Suggests "false";
Acquire::Languages "none";
Acquire::Retries "5";
Dpkg::Use-Pty "0";
EOF

# Replace any stock Debian source files, which would clash with ours.
rm -f /etc/apt/sources.list
{ grep -lsE "(deb|security)[.]debian[.]org" /etc/apt/sources.list.d/* || true; } | xargs -r rm -f
cat > /etc/apt/sources.list.d/debian.sources <<EOF
Types: deb
URIs: https://deb.debian.org/debian
Suites: $codename $codename-updates $codename-backports
Components: main contrib non-free non-free-firmware
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg

Types: deb
URIs: https://security.debian.org/debian-security
Suites: $codename-security
Components: main contrib non-free non-free-firmware
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg
EOF
[ -e /usr/share/keyrings/debian-archive-keyring.gpg ] ||
	sed -i 's/archive-keyring.gpg/archive-keyring.pgp/' /etc/apt/sources.list.d/debian.sources

if [ ! -e /etc/ssl/certs/ca-certificates.crt ]; then # a bare Debian can't check HTTPS yet; apt checks signatures anyway
	sed -i 's/https:/http:/' /etc/apt/sources.list.d/debian.sources
	apt-get update -qq
	apt-get install -y -qq ca-certificates
	sed -i 's/http:/https:/' /etc/apt/sources.list.d/debian.sources
fi
apt-get update -qq
apt-get full-upgrade -y -qq

general="build-essential git curl ca-certificates rsync pkg-config meson ninja-build
	cmake ccache python3 python3-pil python3-numpy python3-cairo python3-gi file jq
	debhelper dpkg-dev fakeroot apt-utils devscripts xz-utils zstd unzip p7zip-full bc
	gettext scdoc bash-builtins x11-apps librsvg2-bin imagemagick procps kmod time vorbis-tools"
image="mmdebstrap squashfs-tools xorriso mtools dosfstools e2fsprogs btrfs-progs
	gdisk parted grub-common grub-pc-bin grub-efi-amd64-bin grub-efi-ia32-bin
	uidmap arch-test ntfs-3g cryptsetup-bin"
testing="qemu-system-x86 qemu-system-modules-opengl qemu-utils ovmf ovmf-ia32 swtpm swtpm-tools socat
	tesseract-ocr tesseract-ocr-eng openssh-client sshpass acpica-tools exfatprogs bluez-test-tools
	xvfb xterm freerdp3-shadow-x11 winpr3-utils ffmpeg"
compositor="libwayland-dev wayland-protocols libdrm-dev libgbm-dev libegl-dev libgles-dev
	libinput-dev libxkbcommon-dev libpixman-1-dev libseat-dev libudev-dev libdisplay-info-dev
	libliftoff-dev hwdata libxcb1-dev libxcb-composite0-dev libxcb-dri3-dev libxcb-ewmh-dev
	libxcb-icccm4-dev libxcb-present-dev libxcb-render-util0-dev libxcb-res0-dev
	libxcb-shm0-dev libxcb-damage0-dev libxcb-xfixes0-dev libxcb-xinput-dev libxcb-errors-dev libxcb-image0-dev
	xwayland glslang-tools libvulkan-dev liblcms2-dev libcairo2-dev libpango1.0-dev
	librsvg2-dev libxml2-dev libglib2.0-dev libsfdo-dev libpng-dev libcmocka-dev
	libsystemd-dev libinih-dev libpipewire-0.3-dev
	libfm-qt-dev libkf6windowsystem-dev"
qt="qt6-base-dev qt6-base-private-dev qt6-declarative-dev qt6-declarative-private-dev
	qt6-wayland-dev qt6-wayland-dev-tools qt6-wayland-private-dev qt6-svg-dev qt6-tools-dev
	qt6-tools-dev-tools qt6-l10n-tools liblayershellqtinterface-dev qml6-module-qtquick
	qml6-module-qtquick-controls qml6-module-qtquick-layouts qml6-module-qtquick-window
	qml6-module-qtquick-templates qml6-module-qtquick-shapes qml6-module-qtqml-workerscript
	qml6-module-qtquick-dialogs qml6-module-qtcore qt6-wayland qt6-svg-plugins
	libkf6pulseaudioqt-dev libkf6networkmanagerqt-dev libkf6bluezqt-dev libpolkit-qt6-1-dev unicode-data
	libpam0g-dev libpulse-dev libpolkit-agent-1-dev libpolkit-gobject-1-dev"
session="dbus dbus-user-session grim slurp wlrctl wtype wl-clipboard foot
	fonts-inter fonts-jetbrains-mono fonts-noto-color-emoji fonts-noto-core papirus-icon-theme"
wine="flex bison gcc-mingw-w64-i686 gcc-mingw-w64-x86-64 g++-mingw-w64-x86-64 libfreetype-dev libgnutls28-dev
	libasound2-dev libcups2-dev libdbus-1-dev libfontconfig-dev libgstreamer1.0-dev
	libgstreamer-plugins-base1.0-dev libkrb5-dev libpcap-dev libpcsclite-dev libsane-dev
	libsdl2-dev libusb-1.0-0-dev libv4l-dev libx11-dev libxcomposite-dev libxcursor-dev
	libxext-dev libxfixes-dev libxi-dev libxinerama-dev libxrandr-dev libxrender-dev
	libxxf86vm-dev libxkbregistry-dev ocl-icd-opencl-dev unixodbc-dev libgphoto2-dev
	libavcodec-dev libavformat-dev libavutil-dev libgl-dev"
rust="rustup"

# These must match the versions in the image, so the same rules pick them, and one more that only building needs.
# Anything they bring along stays with $codename.
rules=/etc/apt/preferences.d/maxos-builder
sed "s/\r\$//; s/@CODENAME@/$codename/; s/^Package: src:.*/& src:wayland-protocols/" "$(dirname "$0")/../packages/maxos-base/files/apt-preferences" >$rules
grep -q "wayland-protocols" $rules && ! grep -q @ $rules || { echo "The rules for apt could not be made" >&2; exit 1; }
backports="libwayland-dev libwayland-bin wayland-protocols libxkbcommon-dev libxkbcommon-x11-0 libxkbregistry-dev
	libgbm-dev libegl-mesa0 libgl1-mesa-dri libglx-mesa0 mesa-libgallium mesa-vulkan-drivers"

missing() {
	local p
	for p in "$@"; do
		[ "$(dpkg-query -W -f '${db:Status-Status}' "$p" 2>/dev/null)" = installed ] || echo "$p"
	done
}

if [ "${1:-}" = testing ]; then
	# shellcheck disable=SC2046,SC2086
	todo=$(missing $general $image $testing)
	# shellcheck disable=SC2086
	if [ -n "$todo" ]; then apt-get install -y -q $todo; fi
	echo "Ready for tests: $PRETTY_NAME, $(nproc) threads."
	exit
fi

# shellcheck disable=SC2046,SC2086
if [ -n "$(missing $backports)" ]; then apt-get install -y -q $backports; fi
# shellcheck disable=SC2046,SC2086
todo=$(missing $general $image $testing $compositor $qt $session $wine $rust)
# shellcheck disable=SC2086
if [ -n "$todo" ]; then apt-get install -y -q $todo; fi

# The USB Maker is written in Rust and needs a newer compiler than Debian's. The version
# is pinned in packages/maxos-usb-maker/rust-toolchain.toml.
mkdir -p /var/cache/maxos
export RUSTUP_HOME=/var/cache/maxos/rustup CARGO_HOME=/var/cache/maxos/cargo
rust=$(sed -n 's/^channel = "\(.*\)"\r*$/\1/p' "$(dirname "$0")/../packages/maxos-usb-maker/rust-toolchain.toml")
ls -d "$RUSTUP_HOME/toolchains/$rust"-* >/dev/null 2>&1 ||
	rustup toolchain install "$rust" --profile minimal -t x86_64-pc-windows-gnu --no-self-update
echo "Builder ready: $(. /etc/os-release; echo "$PRETTY_NAME"), $(nproc) threads."
