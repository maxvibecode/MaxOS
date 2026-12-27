import QtQuick
import MaxOS

// A keyboard inside the lock and sign-in screens. No other program can show one there. It has the keys of
// the layout in use, so a password can be typed the way it was on the real keyboard.
Item {
    id: root
    property string layout // "de", or "" for what the computer is set to
    property int number: 0 // which one of several
    property int shift: 0 // 1: for one sign, 2: until it is pressed again
    property bool more: false // AltGr
    signal typed(string text)
    signal erased()
    signal entered()
    readonly property var rows: visible ? KeyMap.rows(layout, number) : []
    readonly property bool hasMore: rows.some(r => r.some(k => k.text[2] !== "" && k.text[2] !== k.text[0]))
    readonly property int gap: 6
    readonly property real unit: (width - gap * 14) / 15 // one key; a row has room for 15
    readonly property int tall: Math.max(38, Math.min(52, unit * 0.86))
    height: 5 * tall + 4 * gap
    onVisibleChanged: { shift = 0; more = false; KeyMap.forget() }
    function press(key) {
        const at = (shift ? 1 : 0) + (more ? 2 : 0)
        const text = KeyMap.type(key.sym[at] || key.sym[shift ? 1 : 0] || key.sym[0])
        if (text !== "")
            typed(text)
        if (shift === 1)
            shift = 0
        more = false
    }

    component Key: Tap {
        id: key
        property real units: 1
        property string text
        property string icon
        property bool on: false
        property bool quiet: false
        width: root.unit * units + root.gap * (units - 1)
        height: root.tall
        focusable: false
        label: text
        Rectangle {
            anchors.fill: parent
            radius: Theme.radiusM
            color: key.on ? Theme.accent : key.pressed ? "#59ffffff" : key.hovered ? "#33ffffff" : key.quiet ? "#17ffffff" : "#26ffffff"
            border { width: 1; color: "#1fffffff" }
        }
        Txt { anchors.centerIn: parent; visible: key.icon === ""; text: key.text; px: Theme.fontSize + 4; color: key.on ? Theme.onAccent : "#ffffff" }
        Icon { anchors.centerIn: parent; visible: key.icon !== ""; name: key.icon; size: 20; color: key.on ? Theme.onAccent : "#ffffff" }
    }
    component Again: Timer { // a key that repeats while it is held
        property bool held: false
        interval: 70
        repeat: true
        running: held && !first.running
        onHeldChanged: if (held) first.restart(); else first.stop()
        property Timer first: Timer { interval: 420 }
    }

    Column {
        spacing: root.gap
        Repeater {
            model: root.rows
            Row {
                id: line
                required property var modelData
                required property int index
                readonly property int row: index
                spacing: root.gap
                Item { visible: line.row === 1 || line.row === 2; width: root.unit * (line.row === 1 ? 0.45 : 0.8); height: 1 }
                Key { visible: line.row === 3; units: 1.5; quiet: true; icon: "ui:shift"; label: qsTr("Shift"); on: root.shift > 0; onClicked: root.shift = (root.shift + 1) % 3 }
                Repeater {
                    model: line.modelData
                    Key {
                        required property var modelData
                        text: modelData.text[(root.shift ? 1 : 0) + (root.more ? 2 : 0)]
                        opacity: text === "" ? 0.35 : 1
                        enabled: text !== ""
                        onClicked: root.press(modelData)
                    }
                }
                Key {
                    id: back
                    visible: line.row === 0
                    width: root.width - x
                    quiet: true
                    icon: "ui:backspace"
                    label: qsTr("Delete the last sign")
                    onClicked: { KeyMap.forget(); root.erased() }
                    Again { held: back.pressed; onTriggered: root.erased() }
                }
                Key { visible: line.row === 2; width: root.width - x; quiet: true; icon: "ui:enter"; label: qsTr("Done"); onClicked: root.entered() }
                Key { visible: line.row === 3; width: root.width - x; quiet: true; icon: "ui:shift"; label: qsTr("Shift"); on: root.shift > 0; onClicked: root.shift = (root.shift + 1) % 3 }
            }
        }
        Row {
            spacing: root.gap
            Key { visible: root.hasMore; units: 2; quiet: true; text: "AltGr"; label: qsTr("More signs"); on: root.more; onClicked: root.more = !root.more }
            Key { units: root.hasMore ? 13 : 15; label: qsTr("Space"); onClicked: { const t = KeyMap.type(0x20); if (t !== "") root.typed(t) } }
        }
    }
}
