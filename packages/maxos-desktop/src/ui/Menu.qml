import QtQuick
import MaxOS

// A menu inside an app window. Entries: { text, icon, action, enabled, checked, separator, danger }
Pop {
    id: root
    property var entries: []
    property int current: -1
    readonly property bool marks: entries.some(e => e.checked !== undefined)
    readonly property bool icons: entries.some(e => e.icon)
    width: Math.max(180, Math.min(380, widest.width + 48 + (icons ? 30 : 0) + (marks ? 24 : 0)))
    height: column.implicitHeight + 12
    // At a point of an item, usually where the mouse is
    function openAt(item, x, y, list) {
        entries = list.filter(e => e)
        owner = item
        current = -1
        shown = true
        const p = item.mapToItem(pane, x, y)
        at = Qt.point(Math.max(6, Math.min(p.x, pane.width - width - 6)), p.y + height > pane.height - 6 ? Math.max(6, p.y - height) : p.y)
        keys.forceActiveFocus()
    }
    // Below an item, like a drop-down list
    function openUnder(item, list) {
        entries = list.filter(e => e)
        owner = item
        current = -1
        shown = true
        place()
        keys.forceActiveFocus()
    }
    function pick(e) {
        if (!e || e.separator || e.enabled === false)
            return
        shown = false
        e.action?.()
    }
    function step(by) {
        for (let i = 0, n = current; i < entries.length; i++) {
            n = (n + by + entries.length) % entries.length
            if (!entries[n].separator && entries[n].enabled !== false) {
                current = n
                return
            }
        }
    }
    onDismissed: shown = false
    TextMetrics { id: widest; font { family: Theme.font; pixelSize: Theme.fontSize } text: root.entries.reduce((a, e) => (e.text ?? "").length > a.length ? e.text : a, "") + "  " }
    Item {
        id: keys
        anchors.fill: parent
        Keys.onUpPressed: root.step(-1)
        Keys.onDownPressed: root.step(1)
        Keys.onReturnPressed: root.pick(root.entries[root.current])
        Keys.onEscapePressed: root.shown = false
    }
    Column {
        id: column
        x: 6
        y: 6
        width: parent.width - 12
        Repeater {
            model: root.entries
            Item {
                id: item
                required property int index
                required property var modelData
                width: column.width
                height: modelData.separator ? 9 : Math.max(32, Theme.fontSize + 19)
                opacity: modelData.enabled === false ? 0.42 : 1
                Rectangle { visible: !!item.modelData.separator; anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 8 } height: 1; color: Theme.line }
                Rectangle { anchors.fill: parent; visible: root.current === item.index && !item.modelData.separator; radius: Theme.radiusM - 1; color: Theme.cardHover }
                Row {
                    visible: !item.modelData.separator
                    anchors { left: parent.left; leftMargin: 10; verticalCenter: parent.verticalCenter }
                    spacing: 11
                    Icon { visible: root.marks; size: 15; name: item.modelData.checked ? "ui:check" : ""; color: Theme.accent; anchors.verticalCenter: parent.verticalCenter }
                    Icon { visible: root.icons; size: 18; name: item.modelData.icon ?? ""; color: item.modelData.danger ? Theme.danger : Theme.textDim; anchors.verticalCenter: parent.verticalCenter }
                    Txt { width: Math.min(implicitWidth, column.width - x - 14); text: item.modelData.text ?? ""; color: item.modelData.danger ? Theme.danger : Theme.text; anchors.verticalCenter: parent.verticalCenter }
                }
                MouseArea { anchors.fill: parent; hoverEnabled: true; enabled: !item.modelData.separator && item.modelData.enabled !== false; onEntered: root.current = item.index; onClicked: root.pick(item.modelData) }
            }
        }
    }
}
