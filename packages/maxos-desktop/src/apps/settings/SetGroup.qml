import QtQuick
import MaxOS

Column {
    id: root
    property string title
    property string note
    property bool plain: false // without the surface behind it
    default property alias rows: card.content
    width: parent ? parent.width : 600
    spacing: 9
    Column {
        width: parent.width
        visible: root.title !== ""
        spacing: 3
        Txt { x: 2; text: root.title; strong: true; px: Theme.fontSize + 1 }
        Txt { x: 2; width: parent.width - 4; visible: root.note !== ""; text: root.note; dim: true; px: Theme.fontSize - 1; wrapMode: Text.WordWrap; elide: Text.ElideNone }
    }
    Card { id: card; width: parent.width; color: root.plain ? "transparent" : Theme.card; border.width: root.plain ? 0 : 1 }
}
