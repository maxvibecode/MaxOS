#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Turns an empty disk of a test machine into one that looks like Windows is on it.
# Runs inside the live system of a virtual machine and refuses to work anywhere else.
#   windows-disk.sh /dev/vda gpt|mbr [asleep|bitlocker] [EFI-PROGRAM]
set -eu
disk=$1 table=$2 state=${3:-} program=${4:-}
[ -d /run/live/medium ] && systemd-detect-virt --quiet --vm || { echo "Only for test machines" >&2; exit 1; }
[ -z "$(lsblk -nro FSTYPE "$disk" | tr -d '\n')" ] || { echo "$disk is not empty" >&2; exit 1; }

if [ "$table" = gpt ]; then
	sfdisk -q "$disk" <<-END
		label: gpt
		size=100M, type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B, name="EFI system partition"
		size=16M, type=E3C9E316-0B5C-4DB8-817D-F92DF00215AE, name="Microsoft reserved partition"
		size=$(($(blockdev --getsize64 "$disk") / 1048576 - 900))M, type=EBD0A0A2-B9E5-4433-87C0-68B6B72699C7, name="Basic data partition"
		type=DE94BBA4-06D1-4D40-A16A-BFD50179D6AC, attrs="RequiredPartition GUID:63"
	END
	udevadm settle
	mkfs.vfat -F32 -n SYSTEM "${disk}1" >/dev/null
	mkdir -p /tmp/w && mount "${disk}1" /tmp/w
	mkdir -p /tmp/w/EFI/Microsoft/Boot /tmp/w/EFI/Boot
	if [ -n "$program" ]; then cp "$program" /tmp/w/EFI/Microsoft/Boot/bootmgfw.efi; else echo test > /tmp/w/EFI/Microsoft/Boot/bootmgfw.efi; fi
	echo BCD > /tmp/w/EFI/Microsoft/Boot/BCD
	umount /tmp/w
	windows=${disk}3 recovery=${disk}4
else
	sfdisk -q "$disk" <<-END
		label: dos
		size=100M, type=7, bootable
		size=$(($(blockdev --getsize64 "$disk") / 1048576 - 700))M, type=7
		type=27
	END
	udevadm settle
	mkfs.ntfs -Q -q -L "System Reserved" "${disk}1"
	mkdir -p /tmp/w && mount -t ntfs-3g "${disk}1" /tmp/w
	mkdir -p /tmp/w/Boot; echo test > /tmp/w/bootmgr; echo BCD > /tmp/w/Boot/BCD
	umount /tmp/w
	windows=${disk}2 recovery=${disk}3
fi
mkfs.ntfs -Q -q "$windows"
mkfs.ntfs -Q -q -L "" "$recovery"
mkdir -p /tmp/w && mount -t ntfs-3g "$windows" /tmp/w
mkdir -p /tmp/w/Windows/System32/config /tmp/w/Users/Alex/Documents /tmp/w/Users/Sam /tmp/w/Users/Public "/tmp/w/Program Files"
echo MZ > /tmp/w/Windows/System32/ntoskrnl.exe
echo "My letter" > /tmp/w/Users/Alex/Documents/letter.txt
# Files spread over the partition, so that making it smaller has to move some
head -c 3000M /dev/urandom > "/tmp/w/Users/Alex/film.mkv"
truncate -s 0 /tmp/w/hiberfil.sys
if [ "$state" = asleep ]; then printf 'HIBR' > /tmp/w/hiberfil.sys; head -c 8192 /dev/zero >> /tmp/w/hiberfil.sys; fi
( cd /tmp/w && sha256sum Users/Alex/film.mkv Users/Alex/Documents/letter.txt > Users/Alex/sums )
umount /tmp/w
if [ "$state" = bitlocker ]; then # the marks by which a locked drive is known
	put() { dd of="$windows" bs=1 seek="$1" conv=notrunc status=none; }
	printf '\353\130\220-FVE-FS-' | put 0
	printf '\073\326\147\111\051\056\330\112\203\231\366\243\071\343\320\001\0\0\020\0\0\0\0\0' | put 160
	printf -- '-FVE-FS-\100\0\002\0' | put 1048576
	udevadm trigger -c change -w "$windows"
fi
udevadm settle
lsblk -o NAME,SIZE,FSTYPE,LABEL "$disk"
