import QtQuick
import MaxOS

// A small floating sheet inside a window, next to its owner
Item {
    id: root
    property Item owner
    property bool shown: false
    default property alias content: sheet.data
    signal dismissed()
    readonly property Item pane: owner && owner.Window.contentItem ? owner.Window.contentItem : null
    property point at: Qt.point(0, 0)
    visible: false
    function place() {
        if (!pane)
            return
        const p = owner.mapToItem(pane, 0, owner.height + 4)
        let y = p.y
        if (y + height > pane.height - 6)
            y = Math.max(6, owner.mapToItem(pane, 0, 0).y - height - 4)
        at = Qt.point(Math.max(6, Math.min(p.x, pane.width - width - 6)), y)
    }
    onShownChanged: if (shown) place()
    onHeightChanged: if (shown) place()
    MouseArea {
        parent: root.pane
        visible: root.shown
        anchors.fill: parent
        z: 999
        acceptedButtons: Qt.AllButtons
        onPressed: root.dismissed()
        onWheel: root.dismissed()
    }
    Rectangle {
        id: sheet
        parent: root.pane
        visible: root.shown
        z: 1000
        x: root.at.x
        y: root.at.y
        width: root.width
        height: root.height
        radius: Theme.radiusM + 3
        color: Theme.dark ? Qt.lighter(Theme.solid, 1.35) : "#ffffff"
        border { width: 1; color: Theme.line }
        focus: root.shown
        Keys.onEscapePressed: root.dismissed()
        Rectangle {
            z: -1
            anchors { fill: parent; margins: -1; topMargin: 3; bottomMargin: -5 }
            radius: parent.radius + 2
            color: Qt.rgba(0, 0, 0, Theme.dark ? 0.22 : 0.08)
        }
    }
}
