import QtQuick
import MaxOS

Tap {
    id: root
    property string icon
    property string title
    property string note
    property bool on: false
    property bool more: false
    signal switched()
    signal opened()
    width: parent.cell
    height: 58
    label: title
    ringRadius: Theme.radius
    opacity: enabled ? 1 : 0.5
    onClicked: switched()
    onRightClicked: opened()
    buttons: Qt.LeftButton | Qt.RightButton
    Rectangle {
        anchors.fill: parent
        radius: Theme.radius
        color: root.on ? (root.pressed ? Qt.darker(Theme.accent, 1.15) : root.hovered ? Qt.lighter(Theme.accent, 1.08) : Theme.accent) : root.pressed ? Theme.cardPressed : root.hovered ? Theme.cardHover : Theme.card
        border { width: root.on ? 0 : 1; color: Theme.line }
        Behavior on color { ColorAnimation { duration: Theme.ms(120) } }
    }
    readonly property color ink: on ? Theme.onAccent : Theme.text
    Icon { id: mark; x: 14; anchors.verticalCenter: parent.verticalCenter; name: root.icon; size: 21; color: root.ink }
    Column {
        anchors { left: mark.right; leftMargin: 12; right: root.more ? arrow.left : parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter }
        spacing: 1
        Txt { width: parent.width; text: root.title; color: root.ink; font.weight: Font.DemiBold; px: Theme.fontSize - 0.5 }
        Txt { width: parent.width; text: root.note; color: root.ink; opacity: 0.75; px: Theme.fontSize - 2 }
    }
    Tap {
        id: arrow
        visible: root.more
        focusable: false
        anchors { right: parent.right; top: parent.top; bottom: parent.bottom }
        width: 34
        label: root.title
        onClicked: root.opened()
        Rectangle { anchors { fill: parent; margins: 4 } radius: Theme.radiusM; color: root.ink; opacity: arrow.hovered ? 0.14 : 0 }
        Rectangle { width: 1; height: parent.height * 0.5; anchors.verticalCenter: parent.verticalCenter; color: root.ink; opacity: 0.2 }
        Icon { anchors.centerIn: parent; name: "ui:chevron-right"; size: 16; color: root.ink }
    }
}
