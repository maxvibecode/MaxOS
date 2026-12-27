import QtQuick
import MaxOS

Flyout {
    id: root
    name: "quick"
    align: "end"
    panelWidth: 384
    panelHeight: page === "" ? main.implicitHeight + 32 : 560
    property string page: ""
    onOpening: { page = Ctl.page; Power.loadModes() }

    Column {
        id: main
        visible: root.page === ""
        x: 16
        y: 16
        width: parent.width - 32
        spacing: 14
        Grid {
            columns: 2
            spacing: 8
            width: parent.width
            readonly property int cell: (width - 8) / 2
            QuickTile {
                visible: Network.hasWifi
                icon: Network.wifiOn ? "ui:wifi-" + Math.max(1, Math.ceil((Network.strength || 100) / 25)) : "ui:wifi-off"
                title: qsTr("Wi-Fi")
                note: !Network.wifiOn ? qsTr("Off") : Network.wifiName || (Network.connecting ? qsTr("Connecting…") : qsTr("Not connected"))
                on: Network.wifiOn
                more: true
                onSwitched: Network.wifiOn = !Network.wifiOn
                onOpened: root.page = "wifi"
            }
            QuickTile {
                visible: !Network.hasWifi
                icon: Network.kind === "wired" ? "ui:wired" : "ui:wired-off"
                title: qsTr("Network")
                note: Network.kind === "wired" ? (Network.online ? qsTr("Connected") : qsTr("No internet")) : qsTr("Not connected")
                on: Network.kind !== "none"
                onSwitched: Ctl.settings("network")
            }
            QuickTile {
                icon: Bluetooth.on ? "ui:bluetooth" : "ui:bluetooth-off"
                title: qsTr("Bluetooth")
                enabled: Bluetooth.available
                note: !Bluetooth.available ? qsTr("Not available") : !Bluetooth.on ? qsTr("Off") : Bluetooth.connectedName || qsTr("On")
                on: Bluetooth.on
                more: Bluetooth.available
                onSwitched: Bluetooth.on = !Bluetooth.on
                onOpened: root.page = "bluetooth"
            }
            QuickTile {
                icon: "ui:bell-off"
                title: qsTr("Do not disturb")
                note: Notifications.quiet ? qsTr("On") : qsTr("Off")
                on: Notifications.quiet
                onSwitched: Notifications.quiet = !Notifications.quiet
            }
            QuickTile {
                icon: "ui:night-light"
                title: qsTr("Night light")
                note: NightLight.on ? qsTr("On") : qsTr("Off")
                on: NightLight.on
                onSwitched: NightLight.on = !NightLight.on
            }
            QuickTile {
                visible: Power.modes.length > 0
                icon: Power.mode === "performance" ? "ui:bolt" : Power.mode === "power-saver" ? "ui:leaf" : "ui:gauge"
                title: qsTr("Power mode")
                note: ({ "performance": qsTr("Best performance"), "balanced": qsTr("Balanced"), "power-saver": qsTr("Battery saver") })[Power.mode] ?? ""
                on: Power.mode !== "balanced"
                onSwitched: { const m = Power.modes; Power.mode = m[(m.indexOf(Power.mode) + 1) % m.length] }
            }
            QuickTile {
                icon: Theme.dark ? "ui:moon" : "ui:sun"
                title: qsTr("Dark style")
                note: Theme.dark ? qsTr("On") : qsTr("Off")
                on: Theme.dark
                onSwitched: Theme.set("mode", Theme.dark ? "light" : "dark")
            }
            QuickTile {
                visible: Network.hasWifi
                icon: "ui:airplane"
                title: qsTr("Airplane mode")
                note: Network.airplane ? qsTr("On") : qsTr("Off")
                on: Network.airplane
                onSwitched: Network.airplane = !Network.airplane
            }
            QuickTile {
                visible: Screens.list.length > 1
                icon: "ui:monitors"
                title: qsTr("Displays")
                note: qsTr("%1 connected").arg(Screens.list.length)
                onSwitched: root.page = "displays"
            }
            QuickTile {
                icon: "ui:screenshot"
                title: qsTr("Screenshot")
                note: qsTr("Pick an area")
                onSwitched: { Ctl.close(); Apps.run(["maxos-screenshot", "area"]) }
            }
        }
        Row {
            visible: Power.hasBrightness
            width: parent.width
            spacing: 12
            Icon { name: "ui:sun"; size: 20; color: Theme.textDim; anchors.verticalCenter: parent.verticalCenter }
            Bar { width: parent.width - 32; label: qsTr("Brightness"); from: 1; value: Power.brightness; onMoved: v => Power.brightness = v }
        }
        Row {
            width: parent.width
            spacing: 6
            Btn {
                kind: "subtle"
                implicitHeight: 30
                px: 15
                icon: Audio.muted || Audio.volume === 0 ? "ui:volume-0" : "ui:volume-" + (Audio.volume > 60 ? 3 : Audio.volume > 25 ? 2 : 1)
                anchors.verticalCenter: parent.verticalCenter
                tip: Audio.muted ? qsTr("Turn sound on") : qsTr("Turn sound off")
                onClicked: Audio.muted = !Audio.muted
            }
            Bar {
                width: parent.width - 76
                label: qsTr("Volume")
                anchors.verticalCenter: parent.verticalCenter
                enabled: Audio.available
                value: Audio.muted ? 0 : Audio.volume
                onMoved: v => Audio.volume = v
                onReleased: Ctl.play("audio-volume-change")
            }
            Btn { kind: "subtle"; implicitHeight: 30; px: 14; icon: "ui:chevron-right"; anchors.verticalCenter: parent.verticalCenter; tip: qsTr("Sound output"); onClicked: root.page = "sound" }
        }
        MediaCard { width: parent.width }
        Item {
            width: parent.width
            height: 34
            Row {
                visible: Power.hasBattery
                anchors.verticalCenter: parent.verticalCenter
                spacing: 8
                x: 4
                BatteryMark { size: 20; anchors.verticalCenter: parent.verticalCenter }
                Txt {
                    anchors.verticalCenter: parent.verticalCenter
                    dim: true
                    text: Power.level + "%" + (Power.full ? "" : Power.minutes > 0 ? "  ·  " + (Power.charging ? qsTr("full in %1") : qsTr("%1 left")).arg(Power.minutes >= 60 ? qsTr("%1 h %2 min").arg(Math.floor(Power.minutes / 60)).arg(Power.minutes % 60) : qsTr("%1 min").arg(Power.minutes)) : "")
                }
            }
            Row {
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                Btn { kind: "subtle"; icon: "ui:settings"; tip: qsTr("Settings"); onClicked: Ctl.settings() }
                Btn { kind: "subtle"; icon: "ui:lock"; tip: qsTr("Lock"); onClicked: { Ctl.close(); Session.lock() } }
                Btn { kind: "subtle"; icon: "ui:power"; tip: qsTr("Power"); onClicked: Ctl.show("power") }
            }
        }
    }

    Item {
        visible: root.page !== ""
        anchors.fill: parent
        Btn { id: back; x: 12; y: 12; kind: "subtle"; icon: "ui:arrow-left"; onClicked: root.page = "" }
        Txt { anchors { left: back.right; leftMargin: 8; verticalCenter: back.verticalCenter } strong: true; px: Theme.fontSize + 1; text: ({ wifi: qsTr("Wi-Fi"), bluetooth: qsTr("Bluetooth"), sound: qsTr("Sound"), displays: qsTr("Displays") })[root.page] ?? "" }
        Loader {
            anchors { fill: parent; topMargin: 54; bottomMargin: 54 }
            active: root.page !== "" && root.openNow
            source: ({ wifi: "WifiList.qml", bluetooth: "BluetoothList.qml", sound: "SoundList.qml", displays: "DisplayList.qml" })[root.page] ?? ""
        }
        Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom; bottomMargin: 52 } height: 1; color: Theme.line }
        Btn {
            anchors { left: parent.left; bottom: parent.bottom; margins: 10 }
            kind: "subtle"
            text: qsTr("More settings")
            onClicked: Ctl.settings({ wifi: "network", bluetooth: "bluetooth", sound: "sound", displays: "display" }[root.page])
        }
    }
}
