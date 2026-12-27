import QtQuick
import MaxOS

// What is playing, from any program
Rectangle {
    id: root
    visible: Media.available
    height: visible ? 74 : 0
    radius: Theme.radius
    color: Theme.card
    border { width: 1; color: Theme.line }
    Icon { id: cover; x: 12; anchors.verticalCenter: parent.verticalCenter; size: 50; radius: Theme.radiusS; name: Media.cover; fallback: "org.maxos.Music" }
    Column {
        anchors { left: cover.right; leftMargin: 12; right: keys.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
        spacing: 2
        Txt { width: parent.width; text: Media.title; font.weight: Font.DemiBold }
        Txt { width: parent.width; text: Media.artist; dim: true; px: Theme.fontSize - 2 }
    }
    Row {
        id: keys
        anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
        Btn { kind: "subtle"; icon: "ui:previous"; onClicked: Media.previous() }
        Btn { kind: "subtle"; icon: Media.playing ? "ui:pause" : "ui:play"; onClicked: Media.toggle() }
        Btn { kind: "subtle"; icon: "ui:next"; onClicked: Media.next() }
    }
}
