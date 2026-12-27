#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Assembles the MaxOS root file system and the bootable ISO.
#
#   image.sh [rootfs|iso|all]
#   image.sh refresh     put changed MaxOS packages into the existing root file
#                        system and write a new ISO; quicker, for development
. "$(dirname "$0")/lib.sh"
need_root

VERSION=$MAXOS_VERSION
ISO=$OUT/MaxOS-$VERSION-amd64.iso
ROOTFS=/var/tmp/maxos-build/rootfs
TREE=/var/tmp/maxos-build/iso
APT_CACHE=/var/cache/maxos/apt
mkdir -p "$APT_CACHE" "$OUT"

# Files that never belong in the image: caches, logs and anything that
# identifies the machine it was built on. They are skipped when compressing.
EXCLUDE=(
	'boot/initrd.img-*' 'proc/*' 'sys/*' 'dev/*' 'run/*' 'tmp/*' 'var/tmp/*' 'var/log/*'
	'var/cache/apt/archives/*.deb' 'var/cache/apt/archives/lock' 'var/cache/apt/archives/partial/*' 'var/cache/apt/*.bin' 'var/lib/apt/lists/*'
	'var/cache/debconf/*-old' 'var/lib/dpkg/*-old' 'var/lib/dbus/machine-id'
	'var/lib/systemd/random-seed' 'etc/ssh/ssh_host_*' 'root/.bash_history'
)

list() { sed 's/#.*//' "$1" | tr -s ' \t\r\n' '\n' | grep .; }

unmount_rootfs() {
	local m
	for m in dev/pts dev sys proc; do
		if mountpoint -q "$ROOTFS/$m"; then umount "$ROOTFS/$m"; fi
	done
}

build_rootfs() {
	say "Installing packages into the image"
	unmount_rootfs
	if grep -q " $ROOTFS/" /proc/mounts; then
		die "something is still mounted under $ROOTFS; unmount it first"
	fi
	rm -rf --one-file-system /var/tmp/maxos-build/rootfs
	mkdir -p "$ROOTFS" "$WORK/hooks"
	local pins=$SRC/packages/maxos-base/files/apt-preferences rules=$SRC/packages/maxos-base/files/dpkg.conf include
	include=$(list "$SRC/image/packages.list" | paste -sd,)
	include+=,$(list "$SRC/image/maxos-packages.list" | paste -sd,)

	cat >"$WORK/hooks/setup" <<-HOOK
		#!/bin/sh
		set -e
		root=\$1
		mkdir -p "\$root/etc/apt/preferences.d" "\$root/var/cache/apt/archives" \\
			"\$root/etc/dpkg/dpkg.cfg.d" "\$root/usr/sbin" "\$root/etc/initramfs-tools"
		sed 's/\r\$//; s/@CODENAME@/$MAXOS_CODENAME/' "$pins" > "\$root/etc/apt/preferences.d/60maxos-backports"
		printf 'Package: *\nPin: release o=MaxOS\nPin-Priority: 1001\n' > "\$root/etc/apt/preferences.d/00maxos-build"
		cp -a "$APT_CACHE/." "\$root/var/cache/apt/archives/"
		# Files that can't be used on any PC stay out, now and in later updates.
		sed 's/\r\$//' "$rules" > "\$root/etc/dpkg/dpkg.cfg.d/80maxos"
		# The packages of the image come without documents and without manuals in other
		# languages, but with the licences the law asks for. Only while the image is made:
		# what people install later brings its documents along.
		cat > "\$root/etc/dpkg/dpkg.cfg.d/90maxos-build" <<-CFG
			path-exclude=/usr/share/doc/*
			path-include=/usr/share/doc/*/copyright
			path-exclude=/usr/share/info/*
			path-exclude=/usr/share/man/??/*
			path-exclude=/usr/share/man/??_*/*
			path-exclude=/usr/share/help/*
		CFG
		# Building in a chroot: don't start services, and build the initramfs once.
		printf '#!/bin/sh\nexit 101\n' > "\$root/usr/sbin/policy-rc.d"
		chmod 755 "\$root/usr/sbin/policy-rc.d"
		printf 'update_initramfs=no\nbackup_initramfs=no\n' > "\$root/etc/initramfs-tools/update-initramfs.conf"
	HOOK
	cat >"$WORK/hooks/customize" <<-HOOK
		#!/bin/sh
		set -e
		cp -n "\$1"/var/cache/apt/archives/*.deb "$APT_CACHE/" 2>/dev/null || true
		rm -f /var/cache/maxos/apt/maxos-*.deb
	HOOK
	chmod 755 "$WORK/hooks/setup" "$WORK/hooks/customize"

	mmdebstrap --mode=root --variant=minbase --format=directory \
		--include="$include" \
		--aptopt='APT::Install-Recommends "false"' \
		--aptopt='APT::Keep-Downloaded-Packages "true"' \
		--aptopt='Acquire::Languages "none"' \
		--aptopt='Acquire::Retries "5"' \
		--dpkgopt='force-confdef' --dpkgopt='force-confold' \
		--skip=essential/unlink \
		--setup-hook="$WORK/hooks/setup" \
		--customize-hook="$WORK/hooks/customize" \
		"$MAXOS_CODENAME" "$ROOTFS" \
		"deb http://deb.debian.org/debian $MAXOS_CODENAME main contrib non-free non-free-firmware" \
		"deb http://deb.debian.org/debian $MAXOS_CODENAME-updates main contrib non-free non-free-firmware" \
		"deb http://security.debian.org/debian-security $MAXOS_CODENAME-security main contrib non-free non-free-firmware" \
		"deb http://deb.debian.org/debian $MAXOS_CODENAME-backports main contrib non-free non-free-firmware" \
		"deb [trusted=yes] copy:$REPO ./" \
		>"$WORK/mmdebstrap.log" 2>&1 || {
		grep -E '^E:|error|unmet|Depends' "$WORK/mmdebstrap.log" | cut -c1-300 | head -40 >&2
		tail -15 "$WORK/mmdebstrap.log" | cut -c1-300 >&2
		die "could not assemble the root file system (log: $WORK/mmdebstrap.log)"
	}
}

refresh_rootfs() {
	say "Updating the packages in the image"
	[ -d "$ROOTFS/usr" ] || die "there is no root file system yet; run image.sh all"
	mount -t proc proc "$ROOTFS/proc"
	mount -t sysfs sys "$ROOTFS/sys"
	mount --bind /dev "$ROOTFS/dev"
	trap unmount_rootfs EXIT
	printf '#!/bin/sh\nexit 101\n' >"$ROOTFS/usr/sbin/policy-rc.d"
	chmod 755 "$ROOTFS/usr/sbin/policy-rc.d"
	printf 'update_initramfs=no\nbackup_initramfs=no\n' >"$ROOTFS/etc/initramfs-tools/update-initramfs.conf"
	rm -f /var/tmp/maxos-build/rootfs/etc/resolv.conf
	cp /etc/resolv.conf "$ROOTFS/etc/resolv.conf"
	mkdir -p "$ROOTFS/var/tmp/new" "$WORK/in-image"
	# Only packages that changed since the last time, or that the image doesn't have yet
	local deb name
	for name in $(list "$SRC/image/maxos-packages.list"); do
		deb=$(ls "$REPO/${name}"_*.deb)
		[ -e "$ROOTFS/var/lib/dpkg/info/$name.list" ] && cmp -s "$deb" "$WORK/in-image/$(basename "$deb")" || cp "$deb" "$ROOTFS/var/tmp/new/"
	done
	chroot "$ROOTFS" sh -c 'missing=
		for p; do dpkg-query -W -f "\${Status}\n" "$p" 2>/dev/null | grep -q "ok installed" || missing="$missing $p"; done
		echo "missing: $missing"
		set -- /var/tmp/new/*.deb
		[ -e "$1" ] || set --
		[ -z "$missing$*" ] || apt-get update -qq
		if [ $# -gt 0 ]; then
			apt-get install -y -q --no-install-recommends --reinstall --allow-downgrades -o Dpkg::Options::=--force-confnew "$@" || exit 1
		fi
		if [ -n "$missing" ]; then apt-get install -y -q --no-install-recommends $missing || exit 1; fi
		apt-get autoremove --purge -y -q' sh \
		$(list "$SRC/image/packages.list") >"$WORK/refresh.log" 2>&1 || {
		tail -20 "$WORK/refresh.log" >&2
		die "could not update the packages (log: $WORK/refresh.log)"
	}
	rm -rf /var/tmp/maxos-build/rootfs/var/tmp/new
	cp "$REPO"/*.deb "$WORK/in-image/"
	rm -f /var/tmp/maxos-build/rootfs/boot/initrd.img-*
	unmount_rootfs
	trap - EXIT
}

configure_rootfs() {
	say "Configuring the image"
	mount -t proc proc "$ROOTFS/proc"
	mount -t sysfs sys "$ROOTFS/sys"
	mount --bind /dev "$ROOTFS/dev"
	trap unmount_rootfs EXIT

	rm -f /var/tmp/maxos-build/rootfs/etc/apt/preferences.d/00maxos-build \
		/var/tmp/maxos-build/rootfs/etc/apt/apt.conf.d/99mmdebstrap \
		/var/tmp/maxos-build/rootfs/etc/dpkg/dpkg.cfg.d/99mmdebstrap \
		/var/tmp/maxos-build/rootfs/etc/dpkg/dpkg.cfg.d/90maxos-build \
		/var/tmp/maxos-build/rootfs/etc/apt/sources.list \
		/var/tmp/maxos-build/rootfs/etc/apt/sources.list.d/*.list
	sed "s/CODENAME/$MAXOS_CODENAME/g" "$SRC/packages/maxos-tools/files/debian.sources" >"$ROOTFS/etc/apt/sources.list.d/debian.sources"

	local hook name
	for hook in "$SRC"/image/hooks/*; do
		[ -f "$hook" ] || continue
		name=$(basename "$hook")
		say "  $name"
		sed 's/\r$//' "$hook" >"$ROOTFS/root/hook"
		chroot "$ROOTFS" /bin/bash -e /root/hook >"$WORK/hook-$name.log" 2>&1 || {
			tail -20 "$WORK/hook-$name.log" >&2
			die "image hook $name failed"
		}
		rm -f /var/tmp/maxos-build/rootfs/root/hook
	done

	# "app list" shows what people added themselves, so it has to know what was there before
	chroot "$ROOTFS" apt-mark showmanual >"$ROOTFS/usr/share/maxos/base-packages"

	say "  boot files"
	printf 'update_initramfs=yes\nbackup_initramfs=no\n' >"$ROOTFS/etc/initramfs-tools/update-initramfs.conf"
	chroot "$ROOTFS" update-initramfs -c -k all >"$WORK/initramfs.log" 2>&1 || {
		tail -20 "$WORK/initramfs.log" >&2
		die "could not create the initramfs"
	}
	unmount_rootfs
	trap - EXIT

	# The package list goes on the ISO so every version can be traced.
	dpkg-query --admindir="$ROOTFS/var/lib/dpkg" -W -f '${Package}\t${Version}\t${source:Package}\n' \
		>"$OUT/MaxOS-$VERSION-packages.txt"

	rm -f /var/tmp/maxos-build/rootfs/usr/sbin/policy-rc.d /var/tmp/maxos-build/rootfs/etc/resolv.conf
	ln -s ../run/systemd/resolve/stub-resolv.conf "$ROOTFS/etc/resolv.conf"
	: >"$ROOTFS/etc/machine-id"
	echo maxos >"$ROOTFS/etc/hostname"
	printf '127.0.0.1\tlocalhost\n127.0.1.1\tmaxos\n::1\tlocalhost ip6-localhost ip6-loopback\n' >"$ROOTFS/etc/hosts"
}

build_iso() {
	local grub=$TREE/boot/grub gr=$ROOTFS/usr/lib/grub kernel initrd
	rm -rf /var/tmp/maxos-build/iso
	mkdir -p "$TREE/live" "$TREE/.disk" "$grub/fonts" "$grub/x86_64-efi" "$grub/i386-pc" "$TREE/EFI/BOOT"

	kernel=$(ls "$ROOTFS"/boot/vmlinuz-* | sort -V | tail -1)
	initrd=$(ls "$ROOTFS"/boot/initrd.img-* | sort -V | tail -1)
	cp "$kernel" "$TREE/live/vmlinuz"
	cp "$initrd" "$TREE/live/initrd.img"

	say "Compressing the system"
	mksquashfs "$ROOTFS" "$TREE/live/filesystem.squashfs" -noappend -quiet -no-progress -processors "$JOBS" \
		-comp zstd -Xcompression-level "${SQUASH_LEVEL:-19}" -b 512K -xattrs \
		-wildcards -e "${EXCLUDE[@]}" >"$WORK/squashfs.log" 2>&1 || {
		tail "$WORK/squashfs.log" >&2
		die "mksquashfs failed"
	}
	du -sbx "$ROOTFS" | cut -f1 >"$TREE/live/filesystem.size"
	echo "MaxOS $VERSION amd64 $(date -u +%Y%m%d)" >"$TREE/.disk/info"
	cp "$OUT/MaxOS-$VERSION-packages.txt" "$TREE/packages.txt"

	say "Writing the boot loader"
	sed 's/\r$//' "$SRC/image/grub-live.cfg" >"$grub/grub.cfg"
	if [ -d "$ROOTFS/usr/share/maxos/grub-theme" ]; then
		cp -r "$ROOTFS/usr/share/maxos/grub-theme" "$grub/theme"
		cp -r "$ROOTFS/usr/share/maxos/grub-theme-drawn" "$grub/theme-drawn"
	fi
	cp "$ROOTFS/usr/share/grub/unicode.pf2" "$grub/fonts/"
	cp "$gr"/x86_64-efi/*.mod "$gr"/x86_64-efi/*.lst "$grub/x86_64-efi/"
	cp "$gr"/i386-pc/*.mod "$gr"/i386-pc/*.lst "$grub/i386-pc/"

	# UEFI: Debian's signed shim and GRUB, unchanged, so Secure Boot can stay on.
	cp "$ROOTFS/usr/lib/shim/shimx64.efi.signed" "$TREE/EFI/BOOT/BOOTX64.EFI"
	cp "$ROOTFS/usr/lib/shim/mmx64.efi.signed" "$TREE/EFI/BOOT/mmx64.efi"
	cp "$gr/x86_64-efi-signed/gcdx64.efi.signed" "$TREE/EFI/BOOT/grubx64.efi"

	# 32-bit UEFI firmware on 64-bit processors (some small tablets and laptops).
	if [ -d "$gr/i386-efi" ]; then
		mkdir -p "$grub/i386-efi"
		cp "$gr"/i386-efi/*.mod "$gr"/i386-efi/*.lst "$grub/i386-efi/"
		printf 'search --file --set=root /.disk/info\nset prefix=($root)/boot/grub\nconfigfile $prefix/grub.cfg\n' >"$WORK/embed.cfg"
		grub-mkimage -d "$gr/i386-efi" -O i386-efi -o "$TREE/EFI/BOOT/BOOTIA32.EFI" -p /boot/grub -c "$WORK/embed.cfg" \
			part_gpt part_msdos fat iso9660 udf search search_fs_file configfile normal linux loopback \
			all_video gfxterm gfxterm_background png jpeg font test echo sleep
	fi

	local efi=/var/tmp/maxos-build/efi.img size
	size=$(($(du -sk "$TREE/EFI" | cut -f1) + 1024))
	rm -f /var/tmp/maxos-build/efi.img
	mkfs.vfat -C -F 12 -n MAXOS_EFI "$efi" $((size / 32 * 32 + 32)) >/dev/null
	mcopy -s -i "$efi" "$TREE/EFI" ::/

	# BIOS: GRUB as an El Torito image, also started from a USB drive's MBR.
	grub-mkimage -d "$gr/i386-pc" -O i386-pc-eltorito -o "$grub/i386-pc/eltorito.img" -p /boot/grub \
		biosdisk iso9660 part_msdos part_gpt search search_fs_file configfile normal test

	(
		cd "$TREE"
		find . -type f ! -name sha256sums.txt ! -name eltorito.img ! -name boot.cat -print0 |
			sort -z | xargs -0 sha256sum >sha256sums.txt
	)

	say "Writing the ISO"
	local new=$WORK/new.iso
	rm -f "$ISO" "$ISO.sha256" "$ISO.part" "$new"
	xorriso -as mkisofs -r -V "MAXOS" -o "$new" -J -joliet-long -iso-level 3 \
		--grub2-mbr "$gr/i386-pc/boot_hybrid.img" --protective-msdos-label \
		-partition_cyl_align off -partition_offset 16 --mbr-force-bootable \
		-append_partition 2 28732ac11ff8d211ba4b00a0c93ec93b "$efi" -appended_part_as_gpt \
		-iso_mbr_part_type a2a0d0ebe5b9334487c068b6b72699c7 \
		-c /boot/grub/boot.cat \
		-b /boot/grub/i386-pc/eltorito.img -no-emul-boot -boot-load-size 4 -boot-info-table --grub2-boot-info \
		-eltorito-alt-boot -e '--interval:appended_partition_2:::' -no-emul-boot \
		"$TREE" >"$WORK/xorriso.log" 2>&1 || {
		tail "$WORK/xorriso.log" >&2
		die "xorriso failed"
	}
	# Windows' drives refuse to be written to while memory is short. Then only the copy is made again.
	local try
	for try in 1 2 3 4; do
		cp "$new" "$ISO.part" && cmp -s "$new" "$ISO.part" && mv "$ISO.part" "$ISO" && break
		[ "$try" -lt 4 ] || die "The ISO can't be written to $OUT. It is in $new"
		say "Copying the ISO failed, trying again"
		sleep $((try * 5))
	done
	rm -f "$new"
	(cd "$OUT" && sha256sum "$(basename "$ISO")" >"$(basename "$ISO").sha256")
	# What the USB Maker asks for: put this file next to the ISO on a web server
	printf '{"version": "%s", "file": "%s", "size": %s, "sha256": "%s"}\n' "$VERSION" "$(basename "$ISO")" \
		"$(stat -c %s "$ISO")" "$(cut -d' ' -f1 "$ISO.sha256")" >"$OUT/latest.json"
	say "Finished: $ISO ($(du -h "$ISO" | cut -f1))"
}

case ${1:-all} in
rootfs) build_rootfs; configure_rootfs ;;
iso) build_iso ;;
all) build_rootfs; configure_rootfs; build_iso ;;
refresh) refresh_rootfs; configure_rootfs; build_iso ;;
*) die "usage: image.sh [rootfs|iso|all|refresh]" ;;
esac
