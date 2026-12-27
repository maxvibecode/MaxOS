# SPDX-License-Identifier: GPL-3.0-or-later
Section=admin
Architecture=all
Depends="maxos-base, maxos-release, python3, flatpak, squashfs-tools, libfuse2t64, desktop-file-utils, python3-apt, python3-cairo, polkitd, pkexec, btrfs-progs, grub-common, grub2-common, grub-pc-bin, grub-efi-amd64-bin, grub-efi-amd64-signed, shim-signed, efibootmgr, os-prober, linux-base, initramfs-tools, passwd, locales, nftables"
Description="MaxOS system tools
 Apps from every source, updates, restore points, the boot menu, the firewall and
 accounts, as used by Settings and from the terminal."

build() {
	python3 policy.py > org.maxos.admin.policy
	python3 -m py_compile files/maxos_*.py
	for file in files/*; do
		if head -c 40 "$file" | grep -q python3; then python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read())' "$file"; fi
		if head -c 40 "$file" | grep -q '^#!/bin/sh'; then sh -n "$file"; fi
	done
}

install_files() {
	install -Dm644 org.maxos.admin.policy "$DEST/usr/share/polkit-1/actions/org.maxos.admin.policy"
	cd files
	install -Dm644 50-maxos.rules "$DEST/usr/share/polkit-1/rules.d/50-maxos.rules"
	install -Dm644 tmpfiles.conf "$DEST/usr/lib/tmpfiles.d/maxos-tools.conf"
	install -Dm644 maxos_system.py "$DEST/usr/lib/maxos/maxos_system.py"
	install -Dm644 maxos_apt.py "$DEST/usr/lib/maxos/maxos_apt.py"
	install -Dm644 maxos_apps.py "$DEST/usr/lib/maxos/maxos_apps.py"
	install -Dm644 maxos_restore.py "$DEST/usr/lib/maxos/maxos_restore.py"
	install -m755 app-admin update-switch update-inside update-work update-rehearse update-sources update-repair packages-changed "$DEST/usr/lib/maxos/"
	install -Dm644 debian.sources "$DEST/usr/share/maxos/debian.sources"
	install -Dm644 flathub.flatpakrepo "$DEST/usr/share/maxos/flathub.flatpakrepo"
	install -Dm644 flathub.flatpakrepo "$DEST/etc/flatpak/remotes.d/flathub.flatpakrepo"
	install -Dm644 app-completion "$DEST/usr/share/bash-completion/completions/app"
	install -Dm755 admin "$DEST/usr/lib/maxos/admin"
	install -Dm755 boot-install "$DEST/usr/lib/maxos/boot-install"
	install -Dm755 boot-menu "$DEST/usr/lib/maxos/boot-menu"
	install -Dm755 before-packages "$DEST/usr/lib/maxos/before-packages"
	install -Dm755 maxos-started "$DEST/usr/lib/maxos/maxos-started"
	mkdir -p "$DEST/usr/bin"
	install -m755 app maxos-restore maxos-update maxos-firewall maxos-sharing maxos-cleanup "$DEST/usr/bin/"
	install -Dm644 apt-restore.conf "$DEST/etc/apt/apt.conf.d/85maxos-restore"
	install -Dm644 dpkg-changed.conf "$DEST/etc/dpkg/dpkg.cfg.d/85maxos-changed"
	install -Dm755 initramfs-hook "$DEST/usr/share/initramfs-tools/hooks/maxos"
	install -Dm755 initramfs-restore "$DEST/usr/share/initramfs-tools/scripts/local-premount/maxos-restore"
	install -Dm755 grub-01_maxos "$DEST/etc/grub.d/01_maxos"
	install -Dm755 grub-10_maxos "$DEST/etc/grub.d/10_maxos"
	install -Dm644 grub-default.cfg "$DEST/etc/default/grub.d/maxos.cfg"
	mkdir -p "$DEST/usr/lib/systemd/system"
	install -m644 ./*.service ./*.timer "$DEST/usr/lib/systemd/system/"
	install -Dm644 user/maxos-app-updates.service "$DEST/usr/lib/systemd/user/maxos-app-updates.service"
}
