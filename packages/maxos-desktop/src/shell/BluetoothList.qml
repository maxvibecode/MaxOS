import QtQuick
import MaxOS

ListView {
    id: root
    property string busy: ""
    property var question: null
    clip: true
    leftMargin: 8
    rightMargin: 8
    boundsBehavior: Flickable.StopAtBounds
    model: Rows { key: "address"; list: Bluetooth.devices }
    Component.onCompleted: Bluetooth.scanning = true
    Component.onDestruction: Bluetooth.scanning = false
    Connections {
        target: Bluetooth
        function onFailed(name, reason) { root.busy = ""; Notifications.tell(name, qsTr("Could not connect: %1").arg(reason), "ui:bluetooth") }
        function onCodeAsked(name, code, typeIn) { root.question = { name, code, typeIn } }
        function onChanged() { if (root.busy) for (const d of Bluetooth.devices) if (d.address === root.busy && d.connected && d.paired) root.busy = "" }
    }
    Txt { anchors.centerIn: parent; visible: root.count === 0; dim: true; text: Bluetooth.on ? qsTr("Looking for devices…") : qsTr("Bluetooth is off") }
    header: Column {
        visible: root.question !== null
        width: root.width
        height: visible ? implicitHeight : 0
        padding: 8
        spacing: 10
        Txt { width: parent.width - 32; wrapMode: Text.WordWrap; text: !root.question ? "" : root.question.typeIn ? qsTr("Type the code shown on %1.").arg(root.question.name) : qsTr("Does %1 show this code?").arg(root.question.name) }
        Txt { visible: !!root.question?.code; text: root.question?.code ?? ""; px: 26; strong: true; font.letterSpacing: 4 }
        Field { id: code; visible: !!root.question?.typeIn; width: parent.width - 32; hint: qsTr("Code") }
        Row {
            spacing: 8
            Btn { kind: "primary"; text: qsTr("Yes, connect"); onClicked: { Bluetooth.answer(true, code.text); root.question = null } }
            Btn { text: qsTr("No"); onClicked: { Bluetooth.answer(false); root.question = null } }
        }
    }
    delegate: Tap {
        id: row
        required property var modelData
        width: root.width - 16
        height: 54
        label: modelData.name
        buttons: Qt.LeftButton | Qt.RightButton
        onClicked: {
            if (modelData.connected) {
                Bluetooth.disconnectFrom(modelData.address)
            } else {
                root.busy = modelData.address
                Bluetooth.connectTo(modelData.address)
            }
        }
        onRightClicked: if (modelData.paired) Bluetooth.remove(modelData.address)
        Rectangle { anchors { fill: parent; margins: 1 } radius: Theme.radiusM; color: row.hovered ? Theme.cardHover : "transparent" }
        Icon { id: icon; x: 12; anchors.verticalCenter: parent.verticalCenter; size: 21; name: "ui:" + row.modelData.kind; color: row.modelData.connected ? Theme.accent : Theme.text }
        Column {
            anchors { left: icon.right; leftMargin: 14; right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
            Txt { width: parent.width; text: row.modelData.name }
            Txt { width: parent.width; visible: text !== ""; dim: true; px: Theme.fontSize - 2; text: root.busy === row.modelData.address ? qsTr("Connecting…") : row.modelData.connected ? qsTr("Connected") + (row.modelData.battery >= 0 ? "  ·  " + row.modelData.battery + "%" : "") : row.modelData.paired ? qsTr("Not connected") : qsTr("New device") }
        }
    }
    Wheel { view: root }
    ScrollMark { parent: root; view: root }
}
