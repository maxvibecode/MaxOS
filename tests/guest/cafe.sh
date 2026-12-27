#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# cafe.sh: a pretend place with Wi-Fi, inside the test machine. The Linux kernel's test driver makes radios that
# hear each other. The second one gets a network of its own with an access point (WPA2 and WPA3, "Cafe",
# password "coffee123"), addresses and a printer; the third one is an old, hidden WPA2 access point ("Attic",
# password "dusty boxes").
set -e
N=cafe D=/run/cafe
mkdir -p $D/spool $D/run-dbus $D/run-avahi
modprobe mac80211_hwsim radios=3
ip netns add $N
point() { # DEVICE NAME PASSWORD CHANNEL ADDRESS EXTRA…
	local device=$1 name=$2 password=$3 channel=$4 address=$5 phy
	shift 5
	phy=$(basename "$(readlink "/sys/class/net/$device/phy80211")")
	nmcli device set "$device" managed no
	sleep 0.5
	iw phy "$phy" set netns name $N
	{
		printf 'ctrl_interface=%s/ctrl\ncountry=US\nap_scan=2\nnetwork={\n\tssid="%s"\n\tmode=2\n\tfrequency=%s\n' "$D" "$name" "$channel"
		printf '\tproto=RSN\n\tpairwise=CCMP\n\tgroup=CCMP\n\tpsk="%s"\n' "$password"
		printf '\t%s\n' "$@"
		echo '}'
	} >"$D/$device.conf"
	ip netns exec $N wpa_supplicant -B -i "$device" -c "$D/$device.conf" -f "$D/$device.log"
	ip netns exec $N ip addr add "$address.1/24" dev "$device"
	ip netns exec $N dnsmasq --interface="$device" --bind-interfaces --dhcp-range="$address.50,$address.99,1h" --dhcp-option=3 --dhcp-option=6 \
		--port=0 --pid-file="$D/$device.pid" --dhcp-leasefile="$D/$device.leases" --log-facility="$D/$device.dhcp" --user=root
}
ip netns exec $N ip link set lo up
point wlan1 Cafe coffee123 2437 10.77.0 'key_mgmt=WPA-PSK SAE' 'ieee80211w=1'
point wlan2 Attic 'dusty boxes' 2462 10.78.0 key_mgmt=WPA-PSK ignore_broadcast_ssid=1

# The printer announces itself like a real one, over a D-Bus and an Avahi of its own
cat >$D/bus.conf <<X
<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>system</type><listen>unix:path=/run/dbus/system_bus_socket</listen><auth>EXTERNAL</auth>
<policy context="default"><allow user="*"/><allow own="*"/><allow send_type="method_call"/><allow send_destination="*"/><allow receive_sender="*"/></policy></busconfig>
X
printf '[server]\nhost-name=cafe-printer\nuse-ipv4=yes\nuse-ipv6=no\nallow-interfaces=wlan1\n[publish]\npublish-workstation=no\n' >$D/avahi.conf
cat >$D/printer.sh <<X
mount --make-rprivate /
mount --bind $D/run-dbus /run/dbus
mkdir -p /run/avahi-daemon
mount --bind $D/run-avahi /run/avahi-daemon
chown avahi:avahi /run/avahi-daemon
dbus-daemon --config-file=$D/bus.conf --fork
avahi-daemon -D -f $D/avahi.conf --no-drop-root
sleep 0.5
exec ippeveprinter -2 -d $D/spool -k -M Pretend -m "Laser 500" -l "On the counter" -p 8631 -s 20,10 "Cafe Printer" >$D/printer.log 2>&1
X
setsid ip netns exec $N unshare -m bash $D/printer.sh >/dev/null 2>&1 &
