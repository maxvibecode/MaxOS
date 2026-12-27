import QtQuick
import MaxOS

// A drive as a bar: what is on it, and what will be
Item {
    id: root
    property var disk
    property var parts: [] // { size, color, title }
    implicitHeight: 14
    readonly property var colors: ["#5b8cff", "#a56bff", "#2ec4b6", "#f7a541", "#f25f8a", "#7c8aa5"]
    readonly property var list: parts.length ? parts : (disk?.partitions ?? []).map((p, i) => ({ start: p.start, size: p.size, color: colors[i % colors.length] })).concat((disk?.free ?? []).map(f => ({ start: f.start, size: f.size, color: "" }))).sort((a, b) => a.start - b.start)
    readonly property real total: Math.max(1, list.reduce((s, p) => s + p.size, 0))
    readonly property int small: 5
    Rectangle { anchors.fill: parent; radius: 4; color: Theme.field; visible: root.list.length === 0; border { width: 1; color: Theme.line } }
    Row {
        id: row
        anchors.fill: parent
        spacing: 2
        Repeater {
            model: root.list
            Rectangle {
                required property var modelData
                height: row.height
                width: Math.max(root.small, (row.width - root.list.length * (root.small + 2)) * modelData.size / root.total + root.small)
                radius: 4
                color: modelData.color === "" ? Theme.field : modelData.color
                border { width: modelData.color === "" ? 1 : 0; color: Theme.line }
            }
        }
    }
}
