import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Start menu")
    readonly property var pinned: (Prefs.revision, Prefs.get("start.pinned", []))
    component Sample: Tap {
        id: sample
        property string kind
        property string text
        readonly property bool on: Theme.startLayout === kind
        width: 210
        height: 176
        label: text
        onClicked: Theme.set("start.layout", kind)
        Rectangle {
            id: paper
            width: parent.width
            height: 142
            radius: Theme.radiusM
            color: Theme.card
            border { width: sample.on || sample.hovered ? 2 : 1; color: sample.on ? Theme.accent : sample.hovered ? Theme.textFaint : Theme.line }
            Rectangle { x: 16; y: 14; width: parent.width - 32; height: 13; radius: 5; color: Theme.cardHover }
            Grid {
                visible: sample.kind === "grid"
                x: 20
                y: 42
                columns: 5
                spacing: 15
                Repeater { model: 10; Rectangle { required property int index; width: 21; height: 21; radius: 6; color: [Theme.accent, Theme.accent2, Theme.textDim, Theme.good, Theme.warn][index * 3 % 5]; opacity: 0.85 } }
            }
            Column {
                visible: sample.kind === "list"
                x: 20
                y: 39
                spacing: 7
                Repeater { model: 5; Row { id: entry; required property int index; spacing: 9; Rectangle { width: 12; height: 12; radius: 4; color: [Theme.accent, Theme.accent2, Theme.textDim, Theme.good, Theme.warn][entry.index]; opacity: 0.85 } Rectangle { y: 4; width: 60 + entry.index * 17 % 50; height: 5; radius: 2; color: Theme.textFaint } } }
            }
            Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 12 } height: 1; color: Theme.line }
        }
        Txt { anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter } text: sample.text; font.weight: sample.on ? Font.DemiBold : Font.Normal }
    }
    SetGroup {
        title: qsTr("Layout")
        plain: true
        Row {
            spacing: 16
            Sample { kind: "grid"; text: qsTr("Pinned apps") }
            Sample { kind: "list"; text: qsTr("List of all apps") }
        }
    }
    SetGroup {
        SetChoice { look: "start.columns"; def: 6; room: 130; icon: "ui:apps"; title: qsTr("Apps in a row"); options: [4, 5, 6, 7, 8].map(n => ({ value: n, text: String(n) })) }
        SetSwitch { look: "start.recent"; def: true; icon: "ui:history"; title: qsTr("Recent files"); note: qsTr("Files you opened lately") }
        Line {
            icon: "ui:trash"
            title: qsTr("Forget recent files")
            note: qsTr("Clears the list, not the files")
            Btn { text: qsTr("Clear"); onClicked: Recents.clear() }
        }
    }
    SetGroup {
        title: qsTr("Pinned apps")
        note: qsTr("Right-click any app in the Start menu to pin it. The arrows change the order.")
        Repeater {
            model: root.pinned
            Line {
                id: pin
                required property string modelData
                required property int index
                readonly property var app: (Apps.revision, Apps.info(modelData))
                visible: !!app.name
                height: visible ? implicitHeight : 0
                icon: app.icon ?? ""
                title: app.name ?? ""
                implicitHeight: 48
                Btn { kind: "subtle"; implicitHeight: 30; icon: "ui:arrow-up"; tip: qsTr("Move up"); enabled: pin.index > 0; onClicked: { const l = [...root.pinned]; l.splice(pin.index - 1, 0, l.splice(pin.index, 1)[0]); Prefs.set("start.pinned", l) } }
                Btn { kind: "subtle"; implicitHeight: 30; icon: "ui:arrow-down"; tip: qsTr("Move down"); enabled: pin.index < root.pinned.length - 1; onClicked: { const l = [...root.pinned]; l.splice(pin.index + 1, 0, l.splice(pin.index, 1)[0]); Prefs.set("start.pinned", l) } }
                Btn { kind: "subtle"; implicitHeight: 30; icon: "ui:unpin"; tip: qsTr("Unpin"); onClicked: Prefs.set("start.pinned", root.pinned.filter(id => id !== pin.modelData)) }
            }
        }
    }
}
