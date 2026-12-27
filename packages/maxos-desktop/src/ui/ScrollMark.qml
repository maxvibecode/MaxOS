import QtQuick
import MaxOS

Rectangle {
    id: root
    required property Flickable view
    readonly property real start: view.originY ?? 0
    readonly property real room: view.height - 8
    readonly property bool useful: view.contentHeight > view.height + 1
    visible: useful && opacity > 0
    z: 5
    x: view.width - width - 3
    y: 4 + (view.contentY - start) / Math.max(1, view.contentHeight - view.height) * (room - height)
    width: area.containsMouse || area.pressed ? 8 : 4
    height: Math.max(28, room * view.height / Math.max(view.contentHeight, 1))
    radius: width / 2
    color: area.pressed ? Theme.accent : Theme.textFaint
    opacity: view.moving || area.containsMouse || area.pressed || recent.running ? 1 : 0.35
    Behavior on opacity { NumberAnimation { duration: Theme.ms(250) } }
    Behavior on width { NumberAnimation { duration: Theme.ms(90) } }
    Timer { id: recent; interval: 900 }
    Connections {
        target: root.view
        function onContentYChanged() { recent.restart() }
    }
    MouseArea {
        id: area
        anchors { fill: parent; leftMargin: -6; rightMargin: -3 }
        hoverEnabled: true
        preventStealing: true
        property real grip: 0
        onPressed: mouse => grip = mouse.y
        onPositionChanged: mouse => {
            if (!pressed)
                return
            const y = mapToItem(root.view, 0, mouse.y).y - grip - 4
            const part = Math.max(0, Math.min(1, y / Math.max(1, root.room - root.height)))
            root.view.contentY = root.start + part * (root.view.contentHeight - root.view.height)
        }
    }
}
