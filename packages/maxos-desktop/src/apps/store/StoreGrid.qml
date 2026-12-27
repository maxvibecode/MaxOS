import QtQuick
import MaxOS

// Apps below a heading, as many side by side as there is room for
Column {
    id: root
    property string title
    property string note
    property string more: "" // the page with all of them
    property var apps: null // null while they are being loaded
    property int rows: 0 // 0: all
    readonly property int columns: Math.max(1, Math.floor((width + 12) / 292))
    readonly property var shown: apps === null ? new Array(columns * Math.max(rows, 3)).fill(null) : rows > 0 ? apps.slice(0, columns * rows) : apps
    width: parent ? parent.width : 600
    spacing: 12
    visible: apps === null || apps.length > 0
    Item {
        visible: root.title !== ""
        width: parent.width
        height: heading.implicitHeight + (about.visible ? about.implicitHeight + 3 : 0)
        Txt { id: heading; text: root.title; px: Theme.fontSize + 5; strong: true }
        Txt { id: about; visible: text !== ""; anchors { top: heading.bottom; topMargin: 3 } width: parent.width - 90; text: root.note; dim: true; px: Theme.fontSize - 1 }
        Btn { visible: root.more !== "" && root.apps !== null; anchors { right: parent.right; verticalCenter: heading.verticalCenter } kind: "subtle"; text: qsTr("Show all"); implicitHeight: 30; onClicked: Shop.go(root.more) }
    }
    Grid {
        columns: root.columns
        spacing: 12
        Repeater {
            model: root.shown
            Item {
                id: cell
                required property var modelData
                width: Math.floor((root.width + 12) / root.columns) - 12
                height: 84
                StoreTile { visible: cell.modelData !== null; anchors.fill: parent; app: cell.modelData }
                Rectangle { // while loading
                    visible: cell.modelData === null
                    anchors.fill: parent
                    radius: Theme.radius
                    color: Theme.card
                    Rectangle { x: 14; anchors.verticalCenter: parent.verticalCenter; width: 50; height: 50; radius: 12; color: Theme.cardHover }
                    Rectangle { x: 78; y: 24; width: parent.width * 0.38; height: 11; radius: 5; color: Theme.cardHover }
                    Rectangle { x: 78; y: 47; width: parent.width * 0.55; height: 9; radius: 4; color: Theme.cardHover }
                }
            }
        }
    }
}
