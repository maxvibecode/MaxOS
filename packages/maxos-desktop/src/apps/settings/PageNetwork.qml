import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Network")
    note: Network.available ? "" : qsTr("The network service is not running.")
    SetGroup {
        Item {
            width: parent.width
            height: 84
            Icon {
                id: mark
                x: 22
                anchors.verticalCenter: parent.verticalCenter
                size: 38
                name: Network.kind === "wifi" ? "ui:wifi-" + Math.max(1, Math.ceil(Network.strength / 25)) : Network.kind === "wired" ? "ui:wired" : Network.kind === "mobile" ? "ui:mobile-data" : "ui:wifi-off"
                color: Network.online ? Theme.accent : Theme.textDim
            }
            Column {
                anchors { left: mark.right; leftMargin: 22; right: sign.left; verticalCenter: parent.verticalCenter }
                spacing: 2
                Txt { width: parent.width; text: Network.kind === "none" ? qsTr("Not connected") : Network.kind === "wired" ? qsTr("Network cable") : Network.name; strong: true; px: Theme.fontSize + 4 }
                Txt { width: parent.width; dim: true; text: Network.connecting ? qsTr("Connecting…") : Network.portal ? qsTr("This network wants you to sign in first") : Network.kind === "none" ? qsTr("Choose a Wi-Fi network below or plug in a cable") : Network.online ? qsTr("You are online") : qsTr("Connected, but the internet cannot be reached") }
            }
            Btn { id: sign; visible: Network.portal; anchors { right: parent.right; rightMargin: 18; verticalCenter: parent.verticalCenter } kind: "primary"; text: qsTr("Sign in"); onClicked: Apps.open("http://detectportal.firefox.com/") }
        }
    }
    SetGroup {
        visible: Network.hasWifi
        title: qsTr("Wi-Fi")
        SetSwitch { icon: "ui:wifi-4"; title: qsTr("Wi-Fi"); on: Network.wifiOn; onToggled: v => Network.wifiOn = v }
        Item {
            width: parent.width
            height: !Network.wifiOn ? 0 : wifi.count ? Math.min(430, wifi.contentHeight + 12) : 120
            visible: Network.wifiOn
            WifiList { id: wifi; anchors { fill: parent; topMargin: 6; bottomMargin: 6 } }
        }
        Line { icon: "ui:eye-off"; title: qsTr("Hidden network"); note: qsTr("A network that does not show its name"); Btn { text: qsTr("Connect…"); onClicked: hidden.open() } }
    }
    SetGroup {
        visible: !!Network.details.address || !!Network.details.address6
        title: qsTr("Details")
        Repeater {
            model: [
                { key: "address", title: qsTr("IP address"), icon: "ui:globe" }, { key: "address6", title: qsTr("IPv6 address"), icon: "ui:globe" }, { key: "gateway", title: qsTr("Router"), icon: "ui:server" },
                { key: "dns", title: qsTr("DNS servers"), icon: "ui:book" }, { key: "speed", title: qsTr("Speed"), icon: "ui:gauge" }, { key: "mac", title: qsTr("Hardware address"), icon: "ui:tag" }, { key: "device", title: qsTr("Device"), icon: "ui:wired" },
            ].filter(r => !!Network.details[r.key])
            Line {
                id: fact
                required property var modelData
                icon: modelData.icon
                title: modelData.title
                implicitHeight: 46
                Txt { anchors.verticalCenter: parent.verticalCenter; dim: true; elide: Text.ElideNone; text: { const v = Network.details[fact.modelData.key]; return fact.modelData.key === "speed" ? qsTr("%1 Mbit/s").arg(v) : Array.isArray(v) ? v.join(", ") : String(v) } }
                Btn { kind: "subtle"; implicitHeight: 30; icon: "ui:copy"; tip: qsTr("Copy"); onClicked: Clipboard.put(String(Network.details[fact.modelData.key])) }
            }
        }
        Line { icon: "ui:sliders"; title: qsTr("Fixed address, DNS and more"); note: qsTr("Every connection with all of its details"); link: true; onClicked: Apps.run(["nm-connection-editor"]) }
    }
    SetGroup {
        title: qsTr("VPN")
        Repeater {
            model: Rows { key: "uuid"; list: Network.vpns }
            Line { id: vpn; required property var modelData; icon: "ui:vpn"; title: modelData.name; note: modelData.active ? qsTr("Connected") : ""; Toggle { anchors.verticalCenter: parent.verticalCenter; label: vpn.title; on: vpn.modelData.active; onToggled: v => Network.setVpn(vpn.modelData.uuid, v) } }
        }
        Line { icon: "ui:plus"; title: qsTr("Add a VPN"); note: qsTr("With the file you got from your work or provider (WireGuard .conf or OpenVPN .ovpn)"); Btn { text: qsTr("Choose a file…"); busy: load.running; onClicked: pick.open() } }
    }
    SetGroup {
        title: qsTr("Share")
        SetSwitch { visible: Network.hasWifi; height: visible ? implicitHeight : 0; id: spot; property bool wanted: false; icon: "ui:hotspot"; title: qsTr("Hotspot"); note: wanted ? qsTr("Name: %1   Password: %2").arg(Session.hostName).arg(secret) : qsTr("Lets your phone use the internet of this computer"); property string secret: Math.random().toString(36).slice(2, 12); on: wanted; onToggled: v => { if (Network.hotspot(v, Session.hostName, secret)) wanted = v } }
        SetLink { page: "sharing"; icon: "ui:folder"; title: qsTr("Sharing"); note: qsTr("Folders and sign-in for other computers in your network") }
        SetSwitch { visible: Network.hasWifi || Bluetooth.available; height: visible ? implicitHeight : 0; icon: "ui:airplane"; title: qsTr("Airplane mode"); note: qsTr("Turns off everything wireless"); on: Network.airplane; onToggled: v => Network.airplane = v }
    }
    Ask {
        id: hidden
        icon: "ui:wifi-4"
        title: qsTr("Connect to a hidden network")
        accept: qsTr("Connect")
        ready: ssid.text !== ""
        onOpened: ssid.take()
        onAccepted: Network.joinHidden(ssid.text, key.text)
        Field { id: ssid; width: parent.width; hint: qsTr("Name of the network") }
        Field { id: key; width: parent.width; hint: qsTr("Password"); secret: true }
    }
    FilePicker { id: pick; title: qsTr("Choose a VPN file"); filters: [qsTr("VPN settings") + "|*.conf *.ovpn"]; onPicked: file => load.run(["nmcli", "connection", "import", "type", file.toLowerCase().endsWith(".ovpn") ? "openvpn" : "wireguard", "file", file]) }
    Job { id: load; onFinished: (code, output, error) => { if (code !== 0) { bad.text = error || output; bad.open() } } }
    Ask { id: bad; title: qsTr("The VPN could not be added"); cancel: "" }
}
