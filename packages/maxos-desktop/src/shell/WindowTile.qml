import QtQuick
import MaxOS

// A window's picture with its title and a close button
Tap {
    id: root
    property AppWindow window
    property bool big: false
    property bool lit: false // chosen with the keyboard
    signal picked()
    label: window ? window.title : ""
    buttons: Qt.LeftButton | Qt.MiddleButton
    onClicked: picked()
    onMiddleClicked: window.closeWindow()
    Rectangle {
        anchors.fill: parent
        radius: Theme.radiusM + 1
        color: root.pressed ? Theme.cardPressed : root.hovered || root.activeFocus || root.lit ? Theme.cardHover : "transparent"
    }
    Icon {
        id: icon
        x: 10
        y: 8
        size: 18
        name: root.window ? root.window.icon : ""
        fallback: "org.maxos.App"
    }
    Txt {
        anchors { left: icon.right; leftMargin: 8; right: shut.left; rightMargin: 4; verticalCenter: icon.verticalCenter }
        text: root.window ? root.window.title : ""
        px: Theme.fontSize - 1
    }
    Btn {
        id: shut
        anchors { right: parent.right; rightMargin: 4; verticalCenter: icon.verticalCenter }
        kind: "subtle"
        icon: "ui:close"
        implicitHeight: 24
        px: 11
        focusable: false
        opacity: root.hovered || hovered ? 1 : 0
        onClicked: root.window.closeWindow()
    }
    Item {
        id: stage
        anchors { left: parent.left; right: parent.right; top: icon.bottom; bottom: parent.bottom; margins: 8 }
        WindowPicture {
            id: picture
            anchors.fill: parent
            window: root.window
            radius: Theme.radiusS
        }
        Icon {
            anchors.centerIn: parent
            visible: !picture.available
            size: root.big ? 72 : 48
            name: root.window ? root.window.icon : ""
            fallback: "org.maxos.App"
        }
    }
}
