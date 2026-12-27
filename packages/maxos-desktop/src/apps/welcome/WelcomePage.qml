import QtQuick
import MaxOS

Scroll {
    id: root
    property string title
    property string note
    default property alias rows: inner.data
    width: parent ? parent.width : 900
    height: parent ? parent.height : 400
    Item {
        width: root.width
        height: inner.implicitHeight + 44
        Column {
            id: inner
            x: 40
            y: 24
            width: parent.width - 80
            spacing: 14
            Column {
                width: parent.width
                spacing: 4
                Txt { text: root.title; px: 21; font.weight: Font.DemiBold }
                Txt { width: parent.width; text: root.note; dim: true; wrapMode: Text.WordWrap; elide: Text.ElideNone }
            }
        }
    }
}
