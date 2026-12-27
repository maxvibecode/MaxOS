import QtQuick
import MaxOS

SetPage {
    title: qsTr("Bluetooth")
    note: Bluetooth.available ? "" : qsTr("This computer has no Bluetooth, or it is switched off in the firmware. A small USB adapter adds it.")
    SetGroup {
        visible: Bluetooth.available
        SetSwitch { icon: "ui:bluetooth"; title: qsTr("Bluetooth"); note: Bluetooth.on ? qsTr("Other devices see this computer as “%1”").arg(Session.hostName) : ""; on: Bluetooth.on; onToggled: v => Bluetooth.on = v }
    }
    SetGroup {
        visible: Bluetooth.available && Bluetooth.on
        title: qsTr("Devices")
        note: qsTr("Put a new device into pairing mode, then choose it here.")
        Item { width: parent.width; height: list.count ? Math.min(560, list.contentHeight + 12) : 130; BluetoothList { id: list; anchors { fill: parent; topMargin: 6; bottomMargin: 6 } } }
    }
    SetGroup {
        visible: Bluetooth.available
        SetLink { page: "sound"; icon: "ui:headphones"; title: qsTr("Headphones and speakers"); note: qsTr("Choose where sound is played") }
        SetLink { page: "mouse"; icon: "ui:mouse"; title: qsTr("Mouse and touchpad") }
    }
}
