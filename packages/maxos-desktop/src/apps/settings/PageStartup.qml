import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Startup apps")
    note: qsTr("These start when you sign in. Fewer of them means a quicker start and more free memory.")
    heading: Btn { kind: "primary"; icon: "ui:plus"; text: qsTr("Add"); onClicked: add.open() }
    SetGroup {
        Line { visible: Autostart.list.length === 0; height: visible ? implicitHeight : 0; icon: "ui:check-circle"; title: qsTr("Nothing starts by itself") }
        Repeater {
            model: Autostart.list
            Line {
                id: row
                required property var modelData
                icon: "ui:bolt"
                title: modelData.name
                note: modelData.note
                Btn { visible: row.modelData.own; kind: "subtle"; icon: "ui:trash"; tip: qsTr("Remove from this list"); onClicked: Autostart.remove(row.modelData.id) }
                Toggle { anchors.verticalCenter: parent.verticalCenter; label: row.title; on: row.modelData.on; onToggled: v => Autostart.set(row.modelData.id, v) }
            }
        }
    }
    Ask {
        id: add
        icon: "ui:bolt"
        title: qsTr("Start an app at sign-in")
        accept: qsTr("Add")
        ready: apps.pick !== ""
        onOpened: { apps.all = Apps.list().map(a => ({ value: a.id, text: a.name, icon: a.icon })); apps.start() }
        onAccepted: Autostart.add(apps.pick)
        PickList { id: apps; hint: qsTr("Find an app"); room: 280; spare: "org.maxos.App"; onTaken: add.agree() }
    }
}
