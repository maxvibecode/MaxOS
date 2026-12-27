import QtQuick
import MaxOS

// All keyboard shortcuts at a glance
Panel {
    id: root
    shown: Ctl.open === "keys"
    display: Ctl.screen
    layer: Panel.Overlay
    scope: "maxos-keys"
    reserve: -1
    keyboard: Panel.AllKeys
    appear: Panel.Scale
    width: Math.min(1080, display.size.width - 80)
    height: Math.min(720, display.size.height - 120)
    readonly property var groups: {
        const out = []
        for (const s of shown ? Shortcuts.list : []) {
            if (s.keys === "" || s.fixed || !s.works)
                continue
            let g = out.find(g => g.name === s.group)
            if (!g)
                out.push(g = { name: s.group, items: [] })
            g.items.push(s)
        }
        return out
    }
    Glass {
        anchors.fill: parent
        radius: Theme.radius + 4
        shadow: Theme.shadow
        strength: Theme.blur
        Sheet { anchors.fill: parent; radius: parent.radius; dense: true }
        Item { focus: true; Keys.onEscapePressed: Ctl.close() }
        Txt { id: head; x: 28; y: 22; text: qsTr("Keyboard shortcuts"); strong: true; px: Theme.fontSize + 7 }
        Row {
            anchors { right: parent.right; rightMargin: 20; verticalCenter: head.verticalCenter }
            spacing: 6
            Btn { kind: "subtle"; text: qsTr("Change shortcuts"); onClicked: Ctl.settings("shortcuts") }
            Btn { kind: "subtle"; icon: "ui:close"; onClicked: Ctl.close() }
        }
        Scroll {
            anchors { fill: parent; topMargin: 66; bottomMargin: 14 }
            pad: 24
            Row {
                spacing: 24
                Repeater {
                    // Three columns of about the same length
                    model: {
                        const columns = [[], [], []], size = [0, 0, 0]
                        for (const g of root.groups) {
                            const i = size.indexOf(Math.min(...size))
                            columns[i].push(g)
                            size[i] += g.items.length + 2
                        }
                        return columns
                    }
                    Column {
                        id: column
                        required property var modelData
                        width: (root.width - 48 - 48) / 3
                        spacing: 18
                        Repeater {
                            model: column.modelData
                            Column {
                                id: group
                                required property var modelData
                                width: column.width
                                spacing: 1
                                Txt { text: group.modelData.name; strong: true; color: Theme.accent; height: 30 }
                                Repeater {
                                    model: group.modelData.items
                                    Item {
                                        id: row
                                        required property var modelData
                                        width: column.width
                                        height: 30
                                        Txt { anchors { left: parent.left; right: caps.left; rightMargin: 10; verticalCenter: parent.verticalCenter } text: row.modelData.title; px: Theme.fontSize - 1 }
                                        KeyCaps { id: caps; anchors { right: parent.right; verticalCenter: parent.verticalCenter } keys: row.modelData.shown }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
