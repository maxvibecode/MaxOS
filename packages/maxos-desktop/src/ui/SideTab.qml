import QtQuick
import MaxOS

// A place in the side bar of an app
Tap {
    id: root
    property string icon
    property bool on: false
    property bool narrow: false
    width: parent ? parent.width : 200
    height: 40
    tip: narrow ? label : ""
    Accessible.role: Accessible.PageTab
    Rectangle { anchors { fill: parent; topMargin: 1; bottomMargin: 1 } radius: Theme.radiusM; color: root.on ? Theme.cardHover : root.hovered ? Theme.card : "transparent" }
    Rectangle { visible: root.on; width: 3; height: 18; radius: 2; color: Theme.accent; anchors.verticalCenter: parent.verticalCenter }
    Icon { id: mark; x: root.narrow ? (root.width - width) / 2 : 14; anchors.verticalCenter: parent.verticalCenter; name: root.icon; size: 20; color: root.on ? Theme.accent : Theme.textDim }
    Txt { visible: !root.narrow; anchors { left: mark.right; leftMargin: 13; right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter } text: root.label; font.weight: root.on ? Font.DemiBold : Font.Medium }
}
