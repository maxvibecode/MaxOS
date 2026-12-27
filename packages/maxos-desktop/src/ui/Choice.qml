import QtQuick
import MaxOS

// A drop-down list. Options: strings, or { value, text, icon }.
Tap {
    id: root
    property var options: []
    property var value
    property int listWidth: 0
    property bool open: false
    signal chosen(var value)
    readonly property var current: {
        for (const o of options)
            if ((o.value ?? o) === value)
                return o
        return null
    }
    implicitHeight: Math.max(32, Theme.fontSize + 19)
    implicitWidth: 180
    label: current ? (current.text ?? current) : ""
    Accessible.role: Accessible.ComboBox
    onClicked: open = !open
    Keys.onUpPressed: step(-1)
    Keys.onDownPressed: step(1)
    function step(by) {
        const at = options.findIndex(o => (o.value ?? o) === value) + by
        if (at >= 0 && at < options.length)
            chosen(options[at].value ?? options[at])
    }
    // The keyboard in the open list: arrows, the first letters of an entry, Enter
    property int at: -1
    property bool byKey: false
    property string typed
    Timer { id: pause; interval: 1000; onTriggered: root.typed = "" }
    onOpenChanged: {
        at = open ? options.findIndex(o => (o.value ?? o) === value) : -1
        byKey = false
        typed = ""
        Qt.callLater(() => open ? list.forceActiveFocus() : root.forceActiveFocus()) // the sheet takes the focus first
    }
    function letters(more) {
        const from = (o, start) => String(o.text ?? o).toLowerCase().startsWith(start)
        typed += more.toLowerCase()
        pause.restart()
        let to = options.findIndex(o => from(o, typed))
        if (to < 0 && [...typed].every(c => c === typed[0])) { // the same letter again: the next one with it
            to = options.findIndex((o, i) => i > at && from(o, typed[0]))
            if (to < 0)
                to = options.findIndex(o => from(o, typed[0]))
        }
        return to < 0 ? options.findIndex(o => String(o.text ?? o).toLowerCase().includes(typed)) : to
    }
    function key(event) {
        const last = options.length - 1
        const steps = { [Qt.Key_Down]: 1, [Qt.Key_Up]: -1, [Qt.Key_PageDown]: 8, [Qt.Key_PageUp]: -8, [Qt.Key_Home]: -last, [Qt.Key_End]: last }
        const letter = event.text >= " " && event.text !== "\x7f" && !(event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))
        let to = -1
        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || (event.key === Qt.Key_Space && typed === "")) {
            event.accepted = true
            at >= 0 ? pick(options[at].value ?? options[at]) : open = false
            return
        }
        if (steps[event.key] !== undefined)
            to = Math.max(0, Math.min(last, at + steps[event.key]))
        else if (letter)
            to = letters(event.text)
        else
            return
        event.accepted = true
        byKey = true
        if (to >= 0) {
            at = to
            list.positionViewAtIndex(to, ListView.Contain)
        }
    }
    // Closing empties the list, and the entry that was clicked is gone with it. So the rest happens out here.
    function pick(entry) {
        open = false
        chosen(entry)
    }
    Rectangle {
        anchors.fill: parent
        radius: Theme.radiusM
        color: root.pressed || root.open ? Theme.cardPressed : root.hovered ? Theme.cardHover : Theme.card
        border { width: 1; color: Theme.line }
    }
    Txt {
        anchors { left: parent.left; leftMargin: 12; right: arrow.left; rightMargin: 6; verticalCenter: parent.verticalCenter }
        text: root.current ? (root.current.text ?? root.current) : ""
    }
    Icon {
        id: arrow
        anchors { right: parent.right; rightMargin: 9; verticalCenter: parent.verticalCenter }
        name: "ui:chevron-down"
        size: 16
        color: Theme.textDim
    }
    Pop {
        id: pop
        owner: root
        shown: root.open
        width: Math.max(root.width, root.listWidth)
        height: Math.min(list.contentHeight + 10, 320)
        onDismissed: root.open = false
        ListView {
            id: list
            anchors { fill: parent; margins: 5 }
            clip: true
            model: root.open ? root.options : []
            boundsBehavior: Flickable.StopAtBounds
            pixelAligned: true
            Keys.onPressed: event => root.key(event)
            delegate: Tap {
                id: item
                required property var modelData
                required property int index
                width: list.width
                height: 34
                focusable: false
                readonly property bool current: (modelData.value ?? modelData) === root.value
                label: modelData.text ?? modelData
                onClicked: root.pick(modelData.value ?? modelData)
                Rectangle {
                    anchors.fill: parent
                    radius: Theme.radiusS
                    color: root.byKey && item.index === root.at ? Theme.alpha(Theme.accent, 0.3) : item.hovered ? Theme.cardHover : item.current ? Theme.card : "transparent"
                }
                Txt {
                    anchors { left: parent.left; leftMargin: 11; right: tick.left; rightMargin: 4; verticalCenter: parent.verticalCenter }
                    text: item.label
                    font.family: root.fontPreview ? item.label : Theme.font
                }
                Icon {
                    id: tick
                    anchors { right: parent.right; rightMargin: 9; verticalCenter: parent.verticalCenter }
                    visible: item.current
                    name: "ui:check"
                    size: 15
                    color: Theme.accent
                }
            }
            Wheel { view: list }
            ScrollMark { parent: list; view: list }
            onModelChanged: Qt.callLater(() => list.positionViewAtIndex(Math.max(0, root.options.findIndex(o => (o.value ?? o) === root.value)), ListView.Center))
        }
    }
    property bool fontPreview: false
}
