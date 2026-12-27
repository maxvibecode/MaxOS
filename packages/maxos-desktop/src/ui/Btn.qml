import QtQuick
import MaxOS

// kind: normal, primary, subtle or danger
Tap {
    id: root
    property string text
    property string icon
    property string kind: "normal"
    property bool busy: false
    property bool checked: false
    property int px: Theme.fontSize
    property int pad: text === "" ? 0 : 14
    readonly property color ink: !enabled ? Theme.textFaint : kind === "primary" ? Theme.onAccent : kind === "danger" ? "#ffffff" : checked ? Theme.accent : Theme.text
    label: text
    implicitHeight: Math.max(32, px + 19)
    implicitWidth: Math.max(implicitHeight, row.implicitWidth + pad * 2)

    Rectangle {
        anchors.fill: parent
        radius: Theme.radiusM
        color: !root.enabled ? Theme.card
            : root.kind === "primary" ? (root.pressed ? Qt.darker(Theme.accent, 1.18) : root.hovered ? Qt.lighter(Theme.accent, 1.10) : Theme.accent)
            : root.kind === "danger" ? (root.pressed ? Qt.darker("#d9405f", 1.15) : root.hovered ? Qt.lighter("#d9405f", 1.12) : "#d9405f")
            : root.kind === "subtle" ? (root.pressed ? Theme.cardPressed : root.hovered ? Theme.cardHover : root.checked ? Theme.card : "transparent")
            : (root.pressed ? Theme.cardPressed : root.hovered ? Theme.cardHover : Theme.card)
        border.width: root.kind === "normal" ? 1 : 0
        border.color: Theme.line
        Behavior on color { ColorAnimation { duration: Theme.ms(90) } }
    }
    Row {
        id: row
        anchors.centerIn: parent
        spacing: 8
        Busy { visible: root.busy; size: root.px + 4; color: root.ink; anchors.verticalCenter: parent.verticalCenter }
        Icon {
            visible: root.icon !== "" && !root.busy
            name: root.icon
            size: root.px + 5
            color: root.ink
            anchors.verticalCenter: parent.verticalCenter
        }
        Txt {
            visible: root.text !== ""
            text: root.text
            px: root.px
            color: root.ink
            font.weight: root.kind === "primary" || root.kind === "danger" ? Font.DemiBold : Font.Medium
            anchors.verticalCenter: parent.verticalCenter
        }
    }
}
