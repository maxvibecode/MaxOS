#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Opens MaxOS in a window, as a computer of its own inside this one. Nothing outside of it changes.
#
#   build.sh try          the ISO from out/, and after an installation in the window, the installed system
#   build.sh try new      the same with an empty drive
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
room=/var/tmp/maxos-build/try
qemu=/usr/lib/x86_64-linux-gnu/qemu

iso=$(find "${MAXOS_OUT:-$here/out}" -maxdepth 1 -name 'MaxOS-*-amd64.iso' 2>/dev/null | sort -V | tail -1)
[ -n "$iso" ] || { echo "There is no ISO in the folder out yet. Build it first." >&2; exit 1; }
[ -e /dev/kvm ] || { echo "Virtual machines are switched off on this computer. In its firmware, the setting is called SVM, VT-x or virtualization." >&2; exit 1; }
if [ ! -e $qemu/ui-gtk.so ]; then
	echo "Getting the window for the virtual computer. This happens only once."
	apt-get update -qq
	apt-get install -y -qq --no-install-recommends qemu-system-x86 qemu-system-gui qemu-utils ovmf >/dev/null
fi
[ "${1:-}" != new ] || rm -rf /var/tmp/maxos-build/try
mkdir -p $room
[ -e $room/drive.qcow2 ] || qemu-img create -q -f qcow2 $room/drive.qcow2 40G
[ -e $room/firmware.fd ] || cp /usr/share/OVMF/OVMF_VARS_4M.fd $room/firmware.fd
cp -u "$iso" $room/maxos.iso # Windows drives are slow from here

sound=()
if [ -S /mnt/wslg/PulseServer ] && [ -e $qemu/audio-pa.so ]; then
	sound=(-audiodev "pa,id=sound,server=unix:/mnt/wslg/PulseServer" -device intel-hda -device "hda-output,audiodev=sound")
fi
cpus=$(nproc)
echo "MaxOS starts in a window. To switch it off, use its own Start menu; closing the window is like pulling the plug."
export GDK_BACKEND=x11
# shellcheck disable=SC2086
exec qemu-system-x86_64 -name MaxOS -machine q35,accel=kvm,vmport=off -cpu host -smp $((cpus < 6 ? cpus : 6)) -m 4G \
	-drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd -drive if=pflash,format=raw,file=$room/firmware.fd \
	-drive file=$room/drive.qcow2,if=virtio,format=qcow2,discard=unmap -cdrom $room/maxos.iso \
	-device virtio-vga,xres=1600,yres=900 -display gtk -device qemu-xhci -device usb-tablet -device usb-kbd \
	-nic user,model=virtio-net-pci -device virtio-rng-pci "${sound[@]}" ${MAXOS_QEMU:-}
