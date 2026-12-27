#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Turns an empty disk of a test machine into one with an older Linux system and a
# partition of its own for personal files.
# Runs inside the live system of a virtual machine and refuses to work anywhere else.
#   linux-disk.sh /dev/vda
set -eu
disk=$1
[ -d /run/live/medium ] && systemd-detect-virt --quiet --vm || { echo "Only for test machines" >&2; exit 1; }
[ -z "$(lsblk -nro FSTYPE "$disk" | tr -d '\n')" ] || { echo "$disk is not empty" >&2; exit 1; }
sfdisk -q "$disk" <<-END
	label: gpt
	size=200M, type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B
	size=22G, type=0FC63DAF-8483-4772-8E79-3D69D8477DE4
	type=0FC63DAF-8483-4772-8E79-3D69D8477DE4
END
udevadm settle
mkfs.vfat -F32 "${disk}1" >/dev/null
mkfs.ext4 -q "${disk}2"
mkfs.ext4 -q -L files "${disk}3"
mkdir -p /tmp/w && mount "${disk}2" /tmp/w
mkdir -p /tmp/w/etc /tmp/w/usr/lib /tmp/w/boot /tmp/w/home
printf 'NAME="Older Linux"\nPRETTY_NAME="Older Linux 9"\nID=older\n' >/tmp/w/usr/lib/os-release
ln -s ../usr/lib/os-release /tmp/w/etc/os-release
umount /tmp/w
mount "${disk}3" /tmp/w
mkdir -p /tmp/w/alex/Documents
echo "My letter" >/tmp/w/alex/Documents/letter.txt
chown -R 1000:1000 /tmp/w/alex
umount /tmp/w
udevadm settle
lsblk -o NAME,SIZE,FSTYPE,LABEL "$disk"
