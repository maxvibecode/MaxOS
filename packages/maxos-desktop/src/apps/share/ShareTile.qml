import QtQuick
import MaxOS

// One thing that can be shared: a display or a window
Tap {
    id: root
    property bool on: false
    property string icon
    property string title
    property string display // its name, or
    property AppWindow window
    label: title
    height: width * 10 / 16 + 34
    ringRadius: Theme.radiusM
    Rectangle {
        anchors.fill: parent
        radius: Theme.radiusM
        color: root.on ? Theme.alpha(Theme.accent, 0.2) : root.hovered ? Theme.cardHover : Theme.card
        border { width: root.on ? 2 : 1; color: root.on ? Theme.accent : Theme.line }
    }
    Item {
        id: stage
        anchors { left: parent.left; right: parent.right; top: parent.top; bottom: name.top; margins: 9; bottomMargin: 7 }
        ShotPicture {
            readonly property var size: Screens.list.find(s => s.name === root.display)?.size ?? Qt.size(16, 10)
            readonly property real fit: Math.min(parent.width / size.width, parent.height / size.height)
            visible: root.display !== ""
            anchors.centerIn: parent
            width: Math.round(size.width * fit)
            height: Math.round(size.height * fit)
            display: root.display
            small: true
        }
        WindowPicture { id: picture; anchors.fill: parent; visible: root.window !== null; window: root.window; radius: Theme.radiusS }
        Icon { anchors.centerIn: parent; visible: root.display === "" && !picture.available; size: 48; name: root.icon; fallback: "org.maxos.App" }
    }
    Icon { id: mark; x: 11; anchors.verticalCenter: name.verticalCenter; size: 17; name: root.icon; fallback: "org.maxos.App"; color: Theme.text }
    Txt { id: name; anchors { left: mark.right; leftMargin: 8; right: parent.right; rightMargin: 11; bottom: parent.bottom; bottomMargin: 9 } text: root.title; px: Theme.fontSize - 1 }
}
