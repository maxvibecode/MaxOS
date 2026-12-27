import QtQuick
import MaxOS

// A field to search in, with the entries that fit below it. The arrow keys, Enter and the mouse choose one.
Column {
    id: root
    property alias hint: find.hint
    property var all: [] // each with "value" and "text", and if they have them "note", "icon" and "also", more words to find it by
    property string pick
    property string mark // the one in use
    property bool atOnce: false // one click takes it
    property string spare // the icon of entries that have none
    property int room: 270
    signal taken(string value)
    readonly property var found: {
        const typed = find.text.toLowerCase().trim(), words = typed.split(" ")
        const rank = e => e.text.toLowerCase().startsWith(typed) ? 0 : (" " + e.text.toLowerCase()).includes(" " + words[0]) ? 1 : 2
        const fits = e => { const t = (e.text + " " + (e.also ?? "")).toLowerCase(); return words.every(w => t.includes(w)) }
        return typed === "" ? all : all.filter(fits).map((e, i) => [rank(e), i, e]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(e => e[2])
    }
    onFoundChanged: { pick = find.text.trim() !== "" && found.length > 0 ? found[0].value : ""; list.positionViewAtBeginning() }
    function start() {
        find.text = ""
        pick = ""
        find.take()
        const at = found.findIndex(e => e.value === mark)
        if (at >= 0)
            list.positionViewAtIndex(at, ListView.Center)
    }
    function step(by) {
        if (found.length === 0)
            return
        const at = found.findIndex(e => e.value === (pick || mark))
        const to = Math.max(0, Math.min(found.length - 1, at + by))
        pick = found[to].value
        list.positionViewAtIndex(to, ListView.Contain)
    }
    width: parent?.width ?? 0
    spacing: 12
    Field {
        id: find
        width: parent.width
        icon: "ui:search"
        clearable: true
        onAccepted: if (root.pick !== "") root.taken(root.pick)
        input.Keys.onDownPressed: root.step(1)
        input.Keys.onUpPressed: root.step(-1)
        input.Keys.onPressed: event => {
            event.accepted = event.key === Qt.Key_PageDown || event.key === Qt.Key_PageUp
            if (event.accepted)
                root.step(event.key === Qt.Key_PageDown ? 6 : -6)
        }
    }
    ListView {
        id: list
        width: parent.width
        height: root.room
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        model: root.found
        delegate: Tap {
            id: item
            required property var modelData
            readonly property bool chosen: modelData.value === root.pick
            width: list.width
            height: modelData.note ? 46 : root.spare !== "" ? 42 : 34
            focusable: false
            label: modelData.text
            onClicked: { root.pick = modelData.value; if (root.atOnce) root.taken(modelData.value) }
            onDoubleClicked: if (!root.atOnce) { root.pick = modelData.value; root.taken(modelData.value) }
            Rectangle { anchors.fill: parent; radius: Theme.radiusS; color: item.chosen ? Theme.alpha(Theme.accent, 0.3) : item.hovered ? Theme.cardHover : "transparent" }
            Icon { visible: root.spare !== ""; x: 10; anchors.verticalCenter: parent.verticalCenter; name: item.modelData.icon ?? ""; fallback: root.spare; size: 26 }
            Column {
                x: root.spare !== "" ? 48 : 12
                width: parent.width - x - 40
                anchors.verticalCenter: parent.verticalCenter
                Txt { width: parent.width; text: item.modelData.text }
                Txt { width: parent.width; visible: !!item.modelData.note; text: item.modelData.note ?? ""; dim: true; px: Theme.fontSize - 2 }
            }
            Icon { visible: root.mark !== "" && item.modelData.value === root.mark; anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter } name: "ui:check"; size: 18; color: Theme.accent }
        }
        Txt { anchors.centerIn: parent; visible: list.count === 0; text: qsTr("Nothing fits"); dim: true }
        Wheel { view: list }
        ScrollMark { parent: list; view: list }
    }
}
