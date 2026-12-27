import QtQuick
import MaxOS

// A question in front of a window. Everything behind it waits.
Item {
    id: root
    property bool shown: false
    property string icon
    property string title
    property string text
    property string accept: qsTr("OK")
    property string cancel: qsTr("Cancel")
    property string other: ""
    property bool danger: false
    property bool ready: true
    property bool stays: false // the owner closes it, for work that takes a while
    property bool busy: false
    property string error
    property int cardWidth: 460
    default property alias content: extra.data
    signal accepted()
    signal rejected()
    signal otherChosen()
    signal opened()
    function open() {
        error = ""
        busy = false
        shown = true
        grab()
        again.start()
        opened()
    }
    // A window that has just opened gives the keyboard to something else once more
    Timer { id: again; interval: 220; onTriggered: if (root.shown && !card.activeFocus) root.grab() }
    function grab() {
        // Enter must not delete anything by accident, so it means "no" where that matters
        if (danger && cancel !== "" && ready) {
            no.forceActiveFocus()
            no.focusReason = Qt.TabFocusReason // shows the ring
        } else {
            card.forceActiveFocus()
        }
    }
    function close() { shown = false }
    function agree() {
        if (!shown || !ready || busy) // Enter in a field arrives twice: from the field and from the card
            return
        if (!stays)
            shown = false
        accepted()
    }
    function refuse() {
        if (busy)
            return
        shown = false
        rejected()
    }
    parent: Window.contentItem
    anchors.fill: parent
    z: 900
    visible: opacity > 0
    opacity: shown ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: Theme.ms(130) } }
    Rectangle { anchors.fill: parent; color: Qt.rgba(0, 0, 0, Theme.dark ? 0.42 : 0.28) }
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; hoverEnabled: true; onWheel: wheel => wheel.accepted = true }
    FocusScope {
        id: card
        width: Math.min(root.cardWidth, root.width - 32)
        height: Math.min(body.implicitHeight + 48, root.height - 24)
        x: Math.round((parent.width - width) / 2)
        y: Math.round((parent.height - height) / 2) + (root.shown ? 0 : 10)
        Behavior on y { NumberAnimation { duration: Theme.ms(160); easing.type: Easing.OutCubic } }
        Keys.onEscapePressed: root.refuse()
        Keys.onReturnPressed: root.agree()
        Rectangle { anchors { fill: parent; margins: -1; topMargin: 4; bottomMargin: -8 } radius: sheet.radius + 2; color: Qt.rgba(0, 0, 0, 0.25) }
        Rectangle { id: sheet; anchors.fill: parent; radius: Theme.radius + 2; color: Theme.dark ? Qt.lighter(Theme.solid, 1.3) : "#ffffff"; border { width: 1; color: Theme.line } }
        Column {
            id: body
            x: 24
            y: 24
            width: parent.width - 48
            spacing: 14
            Row {
                width: parent.width
                spacing: 13
                Icon { id: mark; visible: root.icon !== ""; name: root.icon; size: 30; color: root.danger ? Theme.danger : Theme.accent; anchors.verticalCenter: parent.verticalCenter }
                Txt { width: parent.width - (mark.visible ? 43 : 0); anchors.verticalCenter: parent.verticalCenter; text: root.title; px: Theme.fontSize + 5; strong: true; wrapMode: Text.WordWrap; elide: Text.ElideNone }
            }
            Txt { width: parent.width; visible: root.text !== ""; text: root.text; dim: true; wrapMode: Text.WordWrap; elide: Text.ElideNone; lineHeight: 1.2 }
            Column { id: extra; width: parent.width; spacing: 12; visible: children.length > 0 }
            Txt { width: parent.width; visible: root.error !== ""; text: root.error; color: Theme.danger; wrapMode: Text.WordWrap; elide: Text.ElideNone }
            Item {
                width: parent.width
                height: 40
                Row {
                    anchors { right: parent.right; bottom: parent.bottom }
                    spacing: 9
                    Btn { visible: root.other !== ""; text: root.other; onClicked: { root.shown = false; root.otherChosen() } }
                    Btn { id: no; visible: root.cancel !== ""; text: root.cancel; enabled: !root.busy; onClicked: root.refuse() }
                    Btn { kind: root.danger ? "danger" : "primary"; text: root.accept; enabled: root.ready; busy: root.busy; onClicked: root.agree() }
                }
            }
        }
    }
}
