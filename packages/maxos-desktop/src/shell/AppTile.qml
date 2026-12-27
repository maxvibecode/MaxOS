import QtQuick
import MaxOS

Tap {
    id: root
    property var app: ({})
    property bool pinned: false
    label: app.name ?? ""
    buttons: Qt.LeftButton | Qt.RightButton
    onClicked: { pulse.start(); Apps.launch(app.id) }
    onRightClicked: root.Window.window.appMenu(root, app)
    Rectangle {
        anchors { fill: parent; margins: 2 }
        radius: Theme.radiusM + 2
        color: root.pressed ? Theme.cardPressed : root.hovered || root.activeFocus ? Theme.cardHover : "transparent"
        Behavior on color { ColorAnimation { duration: Theme.ms(90) } }
    }
    Icon {
        id: icon
        anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 13 }
        size: 40
        name: root.app.icon ?? ""
        fallback: "org.maxos.App"
        scale: root.pressed ? 0.92 : 1
        Behavior on scale { NumberAnimation { duration: Theme.ms(90) } }
        SequentialAnimation { id: pulse; NumberAnimation { target: icon; property: "scale"; to: 0.85; duration: Theme.ms(80) } NumberAnimation { target: icon; property: "scale"; to: 1; duration: Theme.ms(120) } }
    }
    Txt {
        anchors { left: parent.left; right: parent.right; margins: 6; top: icon.bottom; topMargin: 7 }
        horizontalAlignment: Text.AlignHCenter
        text: root.app.name ?? ""
        px: Theme.fontSize - 1
        maximumLineCount: 2
        wrapMode: Text.Wrap
        lineHeight: 0.95
    }
}
