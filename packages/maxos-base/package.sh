# SPDX-License-Identifier: GPL-3.0-or-later
Section=admin
Architecture=amd64
Depends='${shlibs:Depends}, base-files, systemd, network-manager, nftables, kmod, util-linux, initramfs-tools, python3'
Description="MaxOS base system configuration
 System identity, security defaults, memory and boot settings for MaxOS."

build() {
	mkdir -p out
	cc -O2 -Wall -Wextra -fstack-protector-strong -D_FORTIFY_SOURCE=3 -o out/audit-rule src/audit-rule.c
}

# units NAME TARGET: adds MaxOS's settings to a unit of another package
units() { install -Dm644 "units/$1" "$DEST/usr/lib/systemd/$2.d/maxos.conf"; }

install_files() {
	install -Dm755 out/audit-rule "$DEST/usr/lib/maxos/audit-rule"
	cd files
	install -Dm644 issue "$DEST/etc/issue"
	install -Dm644 issue "$DEST/etc/issue.net"
	sed -i 's/ \\n \\l//' "$DEST/etc/issue.net"
	sed "s/@CODENAME@/$MAXOS_CODENAME/" apt-preferences >60maxos-backports
	install -Dm644 60maxos-backports "$DEST/etc/apt/preferences.d/60maxos-backports"
	install -Dm644 apt.conf "$DEST/etc/apt/apt.conf.d/80maxos"
	install -Dm644 sysctl.conf "$DEST/usr/lib/sysctl.d/60-maxos.conf"
	install -Dm755 zram "$DEST/usr/lib/maxos/zram"
	install -Dm644 maxos-zram.service "$DEST/usr/lib/systemd/system/maxos-zram.service"
	install -Dm644 system.preset "$DEST/usr/lib/systemd/system-preset/10-maxos.preset"
	install -Dm644 user.preset "$DEST/usr/lib/systemd/user-preset/10-maxos.preset"
	install -Dm644 networkmanager.conf "$DEST/usr/lib/NetworkManager/conf.d/10-maxos.conf"
	install -Dm644 journald.conf "$DEST/usr/lib/systemd/journald.conf.d/10-maxos.conf"
	install -Dm644 system.conf "$DEST/usr/lib/systemd/system.conf.d/10-maxos.conf"
	install -Dm644 sleep.conf "$DEST/usr/lib/systemd/sleep.conf.d/10-maxos.conf"
	install -Dm644 timesyncd.conf "$DEST/usr/lib/systemd/timesyncd.conf.d/10-maxos.conf"
	install -Dm644 firewall.nft "$DEST/usr/lib/maxos/firewall.nft"
	install -Dm644 maxos-firewall.service "$DEST/usr/lib/systemd/system/maxos-firewall.service"
	install -Dm644 initramfs.conf "$DEST/etc/initramfs-tools/conf.d/maxos"
	install -Dm644 udev-framebuffer.rules "$DEST/usr/lib/udev/rules.d/71-maxos-framebuffer.rules"
	install -Dm644 udev-modem.rules "$DEST/usr/lib/udev/rules.d/90-maxos-modem.rules"
	install -Dm644 udev-kvm.rules "$DEST/usr/lib/udev/rules.d/70-maxos-kvm.rules"
	install -Dm644 tmpfiles-kvm.conf "$DEST/usr/lib/tmpfiles.d/maxos-kvm.conf"
	# Programs ask for these two over D-Bus by a second name, which Debian only creates for services
	# that always run. Searching network printers starts the first one.
	ln -s avahi-daemon.service "$DEST/usr/lib/systemd/system/dbus-org.freedesktop.Avahi.service"
	ln -s ModemManager.service "$DEST/usr/lib/systemd/system/dbus-org.freedesktop.ModemManager1.service"
	install -Dm644 modprobe.conf "$DEST/usr/lib/modprobe.d/maxos.conf"
	install -Dm644 dpkg.conf "$DEST/etc/dpkg/dpkg.cfg.d/80maxos"
	units journald.conf system/systemd-journald.service
	units spice-vdagentd.socket.conf system/spice-vdagentd.socket
	units spice-vdagent.conf 'user/app-spice\x2dvdagent@autostart.service'
	units xfs_scrub_all.conf system/xfs_scrub_all.service
	units fwupd.conf system/fwupd.service
	units user-tmpfiles.conf user/systemd-tmpfiles-setup.service
	units user-tmpfiles.conf user/systemd-tmpfiles-clean.timer
	units portal-launchers.conf user/xdg-desktop-portal-rewrite-launchers.service
	# units/fwupd.conf loads them instead
	mkdir -p "$DEST/etc/modules-load.d"
	ln -s /dev/null "$DEST/etc/modules-load.d/fwupd-i2c.conf"
	ln -s /dev/null "$DEST/etc/modules-load.d/fwupd-msr.conf"
}
