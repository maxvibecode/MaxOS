import QtQuick
import MaxOS

// One of several ways to go on, with room for its own settings below
Rectangle {
    id: root
    property bool on: false
    property bool usable: true
    property string icon
    property string title
    property string note
    property string tag
    default property alias extra: more.data
    signal chosen()
    width: parent ? parent.width : 500
    implicitHeight: body.implicitHeight + 34 + (more.visible ? more.implicitHeight + 14 : 0)
    radius: Theme.radius
    color: on ? Theme.alpha(Theme.accent, 0.11) : tap.hovered && usable ? Theme.cardHover : Theme.card
    border { width: on ? 2 : 1; color: on ? Theme.accent : Theme.line }
    Behavior on color { ColorAnimation { duration: Theme.ms(110) } }
    Tap {
        id: tap
        anchors { left: parent.left; right: parent.right; top: parent.top }
        height: body.implicitHeight + 34
        enabled: root.usable
        label: root.title
        ringRadius: Theme.radius
        Accessible.role: Accessible.RadioButton
        Accessible.checked: root.on
        onClicked: root.chosen()
    }
    Icon { id: mark; x: 20; y: 17 + (body.implicitHeight - height) / 2; name: root.icon; size: 28; color: root.on ? Theme.accent : Theme.textDim; opacity: root.usable ? 1 : 0.5 }
    Column {
        id: body
        anchors { left: mark.right; leftMargin: 18; right: ring.left; rightMargin: 16 }
        y: 17
        spacing: 4
        opacity: root.usable ? 1 : 0.62
        Row {
            spacing: 10
            Txt { text: root.title; strong: true; px: Theme.fontSize + 1 }
            Rectangle {
                visible: root.tag !== ""
                width: word.implicitWidth + 16
                height: 20
                radius: 10
                anchors.verticalCenter: parent.verticalCenter
                color: Theme.alpha(Theme.accent, 0.2)
                Txt { id: word; anchors.centerIn: parent; text: root.tag; px: 11; color: Theme.accent; font.weight: Font.DemiBold }
            }
        }
        Txt { width: parent.width; visible: root.note !== ""; text: root.note; dim: true; wrapMode: Text.WordWrap; elide: Text.ElideNone }
    }
    Rectangle {
        id: ring
        visible: root.usable
        width: 20
        height: 20
        radius: 10
        anchors { right: parent.right; rightMargin: 20 }
        y: 17 + (body.implicitHeight - height) / 2
        color: "transparent"
        border { width: root.on ? 6 : 2; color: root.on ? Theme.accent : Theme.textFaint }
    }
    Column {
        id: more
        visible: root.on && children.length > 0
        anchors { left: body.left; right: parent.right; rightMargin: 24 }
        y: body.implicitHeight + 34
        spacing: 12
    }
}
