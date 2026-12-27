import QtQuick
import MaxOS

Tap {
    id: root
    property bool on: false
    signal toggled(bool on)
    implicitWidth: 42
    implicitHeight: 24
    ringRadius: height / 2
    Accessible.role: Accessible.CheckBox
    Accessible.checked: on
    onClicked: root.toggled(!root.on)
    Rectangle {
        anchors.fill: parent
        radius: height / 2
        color: root.on ? (root.hovered ? Qt.lighter(Theme.accent, 1.1) : Theme.accent) : root.hovered ? Theme.cardHover : Theme.card
        border.width: root.on ? 0 : 1
        border.color: Theme.textFaint
        opacity: root.enabled ? 1 : 0.45
        Behavior on color { ColorAnimation { duration: Theme.ms(120) } }
        Rectangle {
            readonly property int gap: root.on ? 3 : 5
            width: root.pressed ? parent.height - gap * 2 + 3 : parent.height - gap * 2
            height: parent.height - gap * 2
            radius: height / 2
            anchors.verticalCenter: parent.verticalCenter
            x: root.on ? parent.width - width - gap : gap
            color: root.on ? Theme.onAccent : Theme.textDim
            Behavior on x { NumberAnimation { duration: Theme.ms(140); easing.type: Easing.OutCubic } }
        }
    }
}
