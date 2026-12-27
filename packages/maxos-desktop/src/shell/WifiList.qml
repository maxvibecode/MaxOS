import QtQuick
import MaxOS

ListView {
    id: root
    property string asking: "" // whose password is being typed
    property string failed: ""
    property string error: ""
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    model: Rows { key: "name"; list: Network.networks }
    Component.onCompleted: Network.scan()
    Timer { interval: 12000; running: true; repeat: true; onTriggered: Network.scan() }
    Connections {
        target: Network
        function onFailed(ssid, reason, wrong) {
            root.failed = ssid
            root.error = reason
            root.asking = wrong ? ssid : ""
        }
        function onJoined() { root.asking = root.failed = root.error = "" }
    }
    Txt { anchors.centerIn: parent; visible: root.count === 0; dim: true; text: Network.wifiOn ? qsTr("Looking for networks…") : qsTr("Wi-Fi is off") }
    delegate: Item {
        id: item
        required property var modelData
        readonly property bool joining: Network.joining === modelData.name
        readonly property bool open: root.asking === modelData.name && !joining
        readonly property bool enterprise: modelData.enterprise
        function join() {
            root.error = ""
            root.forceActiveFocus() // or what is typed meanwhile would still go into the hidden field
            Network.join(modelData.name, password.text, enterprise ? user.text : "")
        }
        onOpenChanged: if (open) Qt.callLater(() => (enterprise ? user : password).take())
        width: root.width
        height: 56 + (form.visible ? form.implicitHeight + 4 : 0)
        Tap {
            id: row
            x: 8
            width: parent.width - 16
            height: 54
            label: item.modelData.name
            onClicked: {
                if (item.joining)
                    return
                root.error = ""
                if (item.modelData.active)
                    Network.leave()
                else if (item.modelData.secure && !item.modelData.known)
                    root.asking = item.open ? "" : item.modelData.name
                else
                    Network.join(item.modelData.name)
            }
            Rectangle { anchors { fill: parent; margins: 1 } radius: Theme.radiusM; color: row.hovered || item.open || item.joining ? Theme.cardHover : "transparent" }
            Icon { id: icon; x: 12; anchors.verticalCenter: parent.verticalCenter; size: 21; name: "ui:wifi-" + Math.max(1, Math.ceil(item.modelData.strength / 25)); color: item.modelData.active ? Theme.accent : Theme.text }
            Column {
                anchors { left: icon.right; leftMargin: 14; right: item.joining ? stop.left : lock.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
                Txt { width: parent.width; text: item.modelData.name; font.weight: item.modelData.active ? Font.DemiBold : Font.Normal }
                Txt { width: parent.width; visible: text !== ""; dim: true; px: Theme.fontSize - 2; text: item.joining ? qsTr("Connecting…") : item.modelData.active ? qsTr("Connected") : item.modelData.known && !form.visible ? qsTr("Saved") : "" }
            }
            Icon { id: lock; visible: item.modelData.secure && !item.joining; anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter } name: "ui:lock"; size: 15; color: Theme.textFaint }
            Btn { id: stop; visible: item.joining; anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter } implicitHeight: 32; text: qsTr("Cancel"); onClicked: { root.asking = ""; Network.cancel() } }
        }
        Column {
            id: form
            readonly property bool wrong: root.failed === item.modelData.name && root.error !== ""
            visible: item.open || wrong && !item.joining
            anchors { left: parent.left; right: parent.right; top: row.bottom; topMargin: 4; leftMargin: 56; rightMargin: 18 }
            spacing: 8
            Txt { visible: form.wrong; text: root.error; color: Theme.danger; px: Theme.fontSize - 1; width: parent.width; wrapMode: Text.WordWrap }
            Field { id: user; visible: item.open && item.enterprise; width: parent.width; hint: qsTr("User name"); onAccepted: password.take() }
            Field { id: password; visible: item.open; width: parent.width; hint: qsTr("Password"); secret: true; onAccepted: if (connect.enabled) item.join() }
            Row {
                visible: item.open
                spacing: 8
                Btn { id: connect; kind: "primary"; text: qsTr("Connect"); enabled: password.text.length > (item.enterprise ? 0 : 7); onClicked: item.join() }
                Btn { text: qsTr("Cancel"); onClicked: { root.asking = ""; root.error = "" } }
            }
            Item { width: 1; height: 2 }
        }
    }
    Wheel { view: root }
    ScrollMark { parent: root; view: root }
}
