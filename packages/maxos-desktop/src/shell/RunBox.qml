import QtQuick
import MaxOS

Flyout {
    id: root
    name: "run"
    align: "start"
    panelWidth: 440
    panelHeight: 176
    onOpening: field.take()
    function go() {
        if (field.text.trim() === "")
            return
        const past = Prefs.get("run.past", [])
        Prefs.set("run.past", [field.text, ...past.filter(p => p !== field.text)].slice(0, 20))
        Ctl.close()
        Apps.runLine(field.text)
        at = -1
    }
    property int at: -1
    Icon { id: mark; x: 22; y: 22; size: 34; name: "ui:chevron-right"; color: Theme.accent }
    Column {
        anchors { left: mark.right; leftMargin: 14; right: parent.right; rightMargin: 22; verticalCenter: mark.verticalCenter }
        spacing: 2
        Txt { text: qsTr("Run"); strong: true; px: Theme.fontSize + 2 }
        Txt { width: parent.width; dim: true; px: Theme.fontSize - 1; text: qsTr("A program, folder, file or web address") }
    }
    Field {
        id: field
        anchors { left: parent.left; right: parent.right; top: mark.bottom; margins: 22; topMargin: 16 }
        text: Prefs.get("run.past", [""])[0] ?? ""
        onAccepted: root.go()
        input.Keys.onUpPressed: step(1)
        input.Keys.onDownPressed: step(-1)
        function step(by) {
            const past = Prefs.get("run.past", [])
            root.at = Math.max(0, Math.min(past.length - 1, root.at + by))
            text = past[root.at] ?? text
        }
    }
    Row {
        anchors { right: parent.right; bottom: parent.bottom; margins: 18 }
        spacing: 8
        Btn { kind: "primary"; text: qsTr("Open"); width: 92; onClicked: root.go() }
        Btn { text: qsTr("Cancel"); width: 92; onClicked: Ctl.close() }
    }
}
