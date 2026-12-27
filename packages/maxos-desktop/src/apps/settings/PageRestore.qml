import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Restore points")
    note: qsTr("A restore point keeps the system as it was: MaxOS, its settings and installed apps. Your own files are not touched when you go back.")
    heading: Btn { kind: "primary"; icon: "ui:plus"; text: qsTr("Make one now"); enabled: root.works; busy: act.running; onClicked: { name.text = ""; make.open(); name.take() } }
    property var points: []
    property bool works: true
    SetGroup {
        Line { visible: root.points.length === 0; height: visible ? implicitHeight : 0; icon: root.works ? "ui:history" : "ui:info"; title: root.works ? qsTr("No restore point yet") : qsTr("Not available here"); note: root.works ? qsTr("MaxOS makes one before every update.") : qsTr("Restore points need MaxOS installed on a disk with the standard layout.") }
        Repeater {
            model: root.points
            Line {
                id: row
                required property var modelData
                icon: modelData.kind === "update" ? "ui:update" : modelData.kind === "app" ? "ui:package" : modelData.kind === "restore" ? "ui:undo" : "ui:pin"
                title: modelData.title
                note: new Date(modelData.time * 1000).toLocaleString(Qt.locale(), Locale.ShortFormat) + "  ·  " + Finder.ago(new Date(modelData.time * 1000))
                Btn { text: qsTr("Go back"); onClicked: { back.point = row.modelData; back.open() } }
                Btn { kind: "subtle"; icon: "ui:trash"; tip: qsTr("Delete"); onClicked: { gone.point = row.modelData; gone.open() } }
            }
        }
    }
    SetGroup {
        Line { icon: "ui:power"; title: qsTr("If MaxOS does not start any more"); note: qsTr("Hold Shift or press Esc right after switching the computer on, and choose “Go back to an earlier state” in the boot menu.") }
    }
    Job { id: list; auto: true; command: ["maxos-restore", "list", "--json"]; onFinished: (code, output) => { try { const s = JSON.parse(output); root.points = s.points; root.works = s.available } catch (e) { root.points = []; root.works = false } } }
    Job { id: act; admin: true; property bool restart: false; onFinished: (code, output, error) => { list.run(); if (code !== 0 && code !== 126) { bad.text = error || output; bad.open() } else if (code === 0 && restart) Session.restart(); restart = false } }
    Ask { id: make; icon: "ui:pin"; title: qsTr("Make a restore point"); accept: qsTr("Make it"); onOpened: name.text = ""; onAccepted: act.run(["restore-create", name.text || qsTr("Made by hand")]); Field { id: name; width: parent.width; hint: qsTr("What is it for? For example: before trying a new driver") } }
    Ask { id: back; property var point: null; icon: "ui:undo"; title: qsTr("Go back to “%1”?").arg(point?.title ?? ""); text: qsTr("The computer restarts. Updates, apps and system settings from after %1 are gone then. Your own files stay as they are. You can go forward again: the current state becomes a restore point, too.").arg(point ? new Date(point.time * 1000).toLocaleString(Qt.locale(), Locale.ShortFormat) : ""); accept: qsTr("Go back and restart"); danger: true; onAccepted: { act.restart = true; act.run(["restore-to", String(point.id)]) } }
    Ask { id: gone; property var point: null; icon: "ui:trash"; title: qsTr("Delete this restore point?"); text: point?.title ?? ""; accept: qsTr("Delete"); danger: true; onAccepted: act.run(["restore-delete", String(point.id)]) }
    Ask { id: bad; icon: "ui:warning"; title: qsTr("This did not work"); cancel: "" }
}
