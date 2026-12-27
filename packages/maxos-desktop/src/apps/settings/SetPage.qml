import QtQuick
import MaxOS

// The right side of Settings: a title and groups of settings below it
Scroll {
    id: root
    property string title
    property string note
    property int wide: 900
    default property alias groups: column.data
    property alias heading: extra.data
    Item {
        width: parent.width
        height: column.y + column.implicitHeight + 36
        Txt { id: name; x: column.x; y: 26; text: root.title; px: Theme.fontSize + 14; strong: true }
        Txt { id: about; visible: text !== ""; anchors { left: name.left; top: name.bottom; topMargin: 5 } width: column.width - extra.width; text: root.note; dim: true; wrapMode: Text.WordWrap; elide: Text.ElideNone }
        Row { id: extra; spacing: 8; anchors { right: column.right; verticalCenter: name.verticalCenter } }
        Column {
            id: column
            readonly property int edge: root.width > 700 ? 36 : 18
            width: Math.min(root.wide, parent.width - edge * 2)
            x: edge
            y: (about.visible ? about.y + about.height : name.y + name.height) + 20
            spacing: 22
        }
    }
}
