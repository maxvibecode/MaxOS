import QtQuick
import MaxOS

// A group of rows on a slightly raised surface
Rectangle {
    id: root
    default property alias content: column.data
    property int pad: 0
    property int spacing: 0
    radius: Theme.radius
    color: Theme.card
    border { width: 1; color: Theme.line }
    implicitHeight: column.implicitHeight + pad * 2
    implicitWidth: column.implicitWidth + pad * 2
    Column {
        id: column
        x: root.pad
        y: root.pad
        width: parent.width - root.pad * 2
        spacing: root.spacing
    }
}
