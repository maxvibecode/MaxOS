# SPDX-License-Identifier: GPL-3.0-or-later
# shares: packages/maxos-session/files/choose-profile
Section=admin
Architecture=amd64
Depends='${shlibs:Depends}, maxos-tools, maxos-session, python3, pci.ids, mokutil, steam-devices, mesa-vulkan-drivers'
Description="Drivers and games on MaxOS
 Looks at the processor, memory and graphics cards of a computer, offers the drivers
 that MaxOS can't bring along and sets games up for the hardware that is there."

build() {
	mkdir -p out
	cc -O2 -Wall -Wextra -fstack-protector-strong -o out/maxos-vulkan src/vulkan.c -lvulkan
	CHOOSE_PROFILE=$SRC/packages/maxos-session/files/choose-profile python3 test/matrix.py
}

install_files() {
	install -Dm755 out/maxos-vulkan "$DEST/usr/lib/maxos/maxos-vulkan"
	cd files
	# From cuda-keyring_1.1-1_all.deb in NVIDIA's archive, checked against its signed Release file
	install -Dm644 -t "$DEST/usr/share/keyrings" nvidia-debian13.asc
	install -Dm644 -t "$DEST/usr/share/maxos" nvidia-580.list
	install -Dm644 maxos_machine.py "$DEST/usr/lib/maxos/maxos_machine.py"
	install -Dm755 drivers-admin "$DEST/usr/lib/maxos/drivers-admin"
	install -Dm755 maxos-drivers "$DEST/usr/bin/maxos-drivers"
	install -Dm755 maxos-game "$DEST/usr/bin/maxos-game"
	install -Dm644 modules.conf "$DEST/usr/lib/modules-load.d/maxos-games.conf"
	install -Dm644 org.maxos.drivers.policy "$DEST/usr/share/polkit-1/actions/org.maxos.drivers.policy"
}
