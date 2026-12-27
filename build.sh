#!/bin/bash
# Builds the MaxOS ISO from a clean checkout:   sudo ./build.sh
#
# It runs on the version of Debian named in release/distribution.conf. On any other
# Linux system it first creates a build environment with that Debian and continues
# inside it. On Windows, run build.cmd, which does the same inside WSL.
#
#   ./build.sh              build everything into out/
#   ./build.sh packages     build only the MaxOS packages
#   ./build.sh image        build only the root file system and ISO
#   ./build.sh usb-maker    build only the USB Maker for Windows and Linux
#   ./build.sh test         run the automated boot, install and feature tests
#   ./build.sh try          open the finished ISO in a window
set -euo pipefail
cd "$(dirname "$0")"
here=$PWD

if [ "$(id -u)" != 0 ]; then exec sudo -E "$0" "$@"; fi

codename=$(. /etc/os-release && echo "${VERSION_CODENAME:-}")
distro=$(. /etc/os-release && echo "${ID:-}")
wanted=$(sed -n 's/^Debian=//p' release/distribution.conf | tr -d '[:space:]')
if [ "$distro" != debian ] || [ "$codename" != "$wanted" ]; then
	command -v debootstrap >/dev/null || {
		echo "Install 'debootstrap' first (for example: apt install debootstrap)." >&2
		exit 1
	}
	env=/var/lib/maxos-builder-$wanted
	[ -e "$env/etc/debian_version" ] || debootstrap --variant=minbase "$wanted" "$env" https://deb.debian.org/debian
	mkdir -p "$env/maxos"
	kvm=()
	[ ! -e /dev/kvm ] || kvm=(--bind=/dev/kvm) # only the tests need it
	exec systemd-nspawn --quiet --directory="$env" --bind="$here:/maxos" --bind-ro=/etc/resolv.conf \
		--capability=all --property=DeviceAllow='block-loop rwm' "${kvm[@]}" \
		/bin/bash /maxos/build.sh "$@"
fi

run() { bash "$here/build/$1" "${@:2}"; }

started=$(date +%s)
case ${1:-all} in
all)
	run setup-builder.sh
	run mkpkg.sh
	run image.sh
	bash "$here/packages/maxos-usb-maker/portable.sh" "${MAXOS_OUT:-$here/out}"
	;;
packages) run mkpkg.sh "${@:2}" ;;
image) run image.sh "${@:2}" ;;
usb-maker) bash "$here/packages/maxos-usb-maker/portable.sh" "${MAXOS_OUT:-$here/out}" ;;
test) exec python3 "$here/tests/run.py" "${@:2}" ;;
try) exec bash "$here/tests/try.sh" "${@:2}" ;;
*) sed -n '2,14p' "$0"; exit 1 ;;
esac
echo "Done in $(($(date +%s) - started)) seconds."
