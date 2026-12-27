import QtQuick
import MaxOS

// One app in a list of the store
Tap {
    id: root
    property var app: null
    readonly property string state_: (Shop.now, Shop.waiting, Shop.changed, Shop.state(app))
    height: 84
    label: app?.name ?? ""
    ringRadius: Theme.radius
    onClicked: Shop.look(app)
    Rectangle {
        anchors.fill: parent
        radius: Theme.radius
        color: root.pressed ? Theme.cardPressed : root.hovered ? Theme.cardHover : Theme.card
        border { width: 1; color: Theme.line }
        Behavior on color { ColorAnimation { duration: Theme.ms(90) } }
    }
    StoreIcon { id: mark; x: 14; anchors.verticalCenter: parent.verticalCenter; size: 50; app: root.app }
    Column {
        anchors { left: mark.right; leftMargin: 13; right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter }
        spacing: 2
        Item {
            width: parent.width
            height: name.implicitHeight
            Txt { id: name; width: Math.min(implicitWidth, parent.width - (tail.visible ? tail.width + 7 : 0)); text: root.app?.name ?? ""; font.weight: Font.DemiBold }
            Icon { id: tail; visible: root.state_ === "here" || root.state_ === "" && !!root.app?.verified; anchors { left: name.right; leftMargin: 6; verticalCenter: name.verticalCenter } name: root.state_ === "here" ? "ui:check-circle" : "ui:shield-check"; size: 15; color: root.state_ === "here" ? Theme.good : Theme.textFaint }
        }
        Txt { visible: !work.visible; width: parent.width; text: root.app?.summary ?? ""; dim: true; px: Theme.fontSize - 1; wrapMode: Text.WordWrap; maximumLineCount: 2; lineHeight: 1.05 }
        Item { visible: work.visible; width: 1; height: 5 }
        Progress { id: work; visible: ["install", "remove", "update", "waiting"].includes(root.state_); width: parent.width; height: 5; part: root.state_ === "waiting" ? 0 : Shop.part }
    }
}
