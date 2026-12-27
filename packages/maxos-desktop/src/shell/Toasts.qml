import QtQuick
import MaxOS

// Messages that just arrived, above the clock
Panel {
    id: root
    property int count: 0
    readonly property bool atTop: Theme.barPosition === "top"
    readonly property bool quiet: Notifications.quiet
    shown: count > 0 && Ctl.open !== "center"
    display: Ctl.screen
    layer: Panel.Overlay
    scope: "maxos-toasts"
    reserve: -1
    appear: Panel.SlideLeft
    edges: (atTop ? Panel.TopEdge : Panel.BottomEdge) | Panel.RightEdge
    marginRight: (Theme.barPosition === "right" ? Ctl.bar : 0) + 10
    marginBottom: (Theme.barPosition === "bottom" ? Ctl.bar : 0) + 10
    marginTop: Ctl.bar + 10
    width: 380
    height: Math.min(Math.max(80, list.implicitHeight), display.size.height - Ctl.bar - 40)
    Column {
        id: list
        width: parent.width
        spacing: 10
        Repeater {
            id: cards
            model: Notifications
            onCountChanged: root.recount()
            Glass {
                id: card
                required property int index
                required property var model
                readonly property bool up: model.popup
                onUpChanged: Qt.callLater(root.recount)
                visible: up
                width: list.width
                height: body.implicitHeight
                radius: Theme.radius
                shadow: Theme.shadow * 0.7
                strength: Theme.blur
                Sheet { anchors.fill: parent; radius: parent.radius; dense: true }
                Rectangle { visible: card.model.urgency === 2; x: 0; width: 4; radius: 2; anchors { top: parent.top; bottom: parent.bottom; topMargin: 14; bottomMargin: 14 } color: Theme.danger }
                NoteCard { id: body; width: parent.width; note: card.model; popup: true }
                HoverHandler { onHoveredChanged: Notifications.holdPopup(card.model.noteId, hovered) }
            }
        }
    }
    function recount() {
        let n = 0
        for (let i = 0; i < cards.count; i++)
            if (cards.itemAt(i)?.up)
                n++
        count = n
    }
    Connections {
        target: Notifications
        function onArrived(id, important, sound) {
            Qt.callLater(root.recount)
            if (!Notifications.quiet || important)
                Ctl.play(sound || (important ? "dialog-warning" : "message-new-instant"))
        }
    }
}
