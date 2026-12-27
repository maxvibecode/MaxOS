import QtQuick
import MaxOS

Item {
    Column {
        anchors.centerIn: parent
        width: Math.min(520, parent.width - 80)
        spacing: 16
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            width: 84
            height: 84
            radius: 42
            color: Theme.alpha(Theme.good, 0.16)
            Icon { anchors.centerIn: parent; name: "ui:check"; size: 42; color: Theme.good }
        }
        Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: qsTr("MaxOS is installed"); px: 26; font.weight: Font.DemiBold }
        Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; dim: true; wrapMode: Text.WordWrap; elide: Text.ElideNone; px: Theme.fontSize + 1; lineHeight: 1.2; text: qsTr("Restart the computer and take the USB drive out when the screen turns dark. Your networks and the look you chose here are already in place.") }
        Item { width: 1; height: 6 }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: 10
            Btn { text: qsTr("Keep trying MaxOS"); implicitHeight: 40; pad: 20; onClicked: Qt.quit() }
            Btn { kind: "primary"; icon: "ui:restart"; text: qsTr("Restart now"); implicitHeight: 40; pad: 22; onClicked: Session.restart() }
        }
    }
}
