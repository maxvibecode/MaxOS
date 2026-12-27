import QtQuick
import MaxOS

/*
 * Messages and questions of scripts and system parts:
 *   maxos-dialog --title T [--text T] [--icon NAME] [--button ID:LABEL]... [--entry HINT|--secret HINT] [--list ID:LABEL]... [--progress]
 * Prints the chosen button on the first line and what was typed or picked on the
 * second. The first button is the main one; closing the window prints nothing.
 * With --progress, "PERCENT TEXT" lines on the standard input move the bar.
 */
AppFrame {
    id: root
    readonly property var given: {
        const o = { title: "MaxOS", text: "", icon: "maxos", buttons: [], entry: "", secret: false, list: [], progress: false, danger: false, details: "" }
        for (let i = 0; i < startArguments.length; i++) {
            const a = startArguments[i], v = startArguments[i + 1] ?? ""
            const pair = s => { const c = s.indexOf(":"); return { id: s.slice(0, c), text: s.slice(c + 1) } }
            if (a === "--button") { o.buttons.push(pair(v)); i++ }
            else if (a === "--list") { o.list.push(pair(v)); i++ }
            else if (a === "--secret") { o.entry = v; o.secret = true; i++ }
            else if (a === "--progress") o.progress = true
            else if (a === "--danger") o.danger = true
            else if (a.startsWith("--")) { o[a.slice(2)] = v; i++ }
        }
        if (o.buttons.length === 0 && !o.progress)
            o.buttons = [{ id: "ok", text: qsTr("OK") }]
        return o
    }
    property string picked: given.list[0]?.id ?? ""
    property real part: -1
    property string state: ""
    title: given.title
    width: 480
    height: Math.min(body.implicitHeight + 48, 640)
    minimumWidth: width
    maximumWidth: width
    minimumHeight: height
    maximumHeight: height
    function answer(id) {
        Lines.write(id)
        if (given.entry !== "")
            Lines.write(field.text)
        else if (given.list.length > 0)
            Lines.write(picked)
        Qt.quit()
    }
    Component.onCompleted: { if (given.progress) Lines.listen(); if (given.entry !== "") field.take(); else keys.forceActiveFocus() }
    Connections {
        target: Lines
        function onRead(line) {
            const m = line.match(/^(-?\d+(?:\.\d+)?)\s*(.*)$/)
            if (m) { root.part = Number(m[1]) / 100; if (m[2]) root.state = m[2] }
        }
        function onEnded() { Qt.quit() }
    }
    Item {
        id: keys
        anchors.fill: parent
        focus: true
        // Where something can get lost, Enter means the last button, which is "no"
        Keys.onReturnPressed: if (root.given.buttons.length) root.answer(root.given.buttons[root.given.danger ? root.given.buttons.length - 1 : 0].id)
        Keys.onEscapePressed: Qt.quit()
        Column {
            id: body
            x: 24
            y: 20
            width: parent.width - 48
            spacing: 16
            Row {
                width: parent.width
                spacing: 16
                Icon { id: mark; name: root.given.icon; size: 44; color: root.given.danger ? Theme.danger : Theme.accent; fallback: "maxos" }
                Column {
                    width: parent.width - mark.width - 16
                    spacing: 7
                    Txt { width: parent.width; text: root.given.title; px: Theme.fontSize + 5; strong: true; wrapMode: Text.WordWrap; elide: Text.ElideNone }
                    Txt { width: parent.width; visible: text !== ""; text: root.given.text.replace(/\\n/g, "\n"); dim: true; wrapMode: Text.Wrap; elide: Text.ElideNone; lineHeight: 1.2 }
                }
            }
            Field { id: field; visible: root.given.entry !== ""; width: parent.width; hint: root.given.entry; secret: root.given.secret; onAccepted: root.answer(root.given.buttons[0].id) }
            Column {
                visible: root.given.list.length > 0
                width: parent.width
                spacing: 3
                Repeater {
                    model: root.given.list
                    Tap {
                        id: item
                        required property var modelData
                        readonly property bool on: root.picked === modelData.id
                        width: parent.width
                        height: 40
                        label: modelData.text
                        onClicked: root.picked = modelData.id
                        onDoubleClicked: root.answer(root.given.buttons[0].id)
                        Rectangle { anchors.fill: parent; radius: Theme.radiusM; color: item.on ? Theme.alpha(Theme.accent, 0.2) : item.hovered ? Theme.cardHover : Theme.card; border { width: 1; color: item.on ? Theme.accent : Theme.line } }
                        Txt { anchors { left: parent.left; right: parent.right; margins: 14; verticalCenter: parent.verticalCenter } text: item.modelData.text; font.weight: Font.Medium }
                    }
                }
            }
            Column {
                visible: root.given.progress
                width: parent.width
                spacing: 9
                Progress { width: parent.width; part: root.part }
                Txt { width: parent.width; text: root.state; dim: true; px: Theme.fontSize - 1 }
            }
            Txt { visible: text !== ""; width: parent.width; text: root.given.details; dim: true; px: Theme.fontSize - 1; wrapMode: Text.WrapAnywhere; maximumLineCount: 8 }
            Row {
                visible: root.given.buttons.length > 0
                anchors.right: parent.right
                spacing: 9
                layoutDirection: Qt.RightToLeft
                Repeater {
                    model: root.given.buttons
                    Btn { required property var modelData; required property int index; kind: index > 0 ? "normal" : root.given.danger ? "danger" : "primary"; text: modelData.text; onClicked: root.answer(modelData.id) }
                }
            }
        }
    }
}
