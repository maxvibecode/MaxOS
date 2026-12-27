import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Default apps")
    note: qsTr("Choose which app opens what.")
    readonly property var kinds: (Apps.revision, Defaults.revision, Defaults.kinds())
    SetGroup {
        Repeater {
            model: root.kinds
            Line {
                id: row
                required property var modelData
                icon: modelData.icon
                title: modelData.title
                Choice { width: 260; anchors.verticalCenter: parent.verticalCenter; label: row.title; options: row.modelData.options.length ? row.modelData.options : [{ value: "", text: qsTr("No app for this yet") }]; value: row.modelData.options.length ? row.modelData.current : ""; onChosen: v => { if (v) Defaults.set(row.modelData.id, v) } }
            }
        }
    }
    SetGroup {
        title: qsTr("By file type")
        Line {
            icon: "ui:file"
            title: type === "" ? qsTr("Choose a file") : Defaults.typeName(type)
            note: type === "" ? qsTr("All files of the same kind will open with the app you choose") : type
            property string type: ""
            id: single
            Choice {
                visible: single.type !== ""
                width: 230
                anchors.verticalCenter: parent.verticalCenter
                options: single.type === "" ? [] : Defaults.appsFor(single.type).map(a => ({ value: a.id, text: a.name }))
                value: (Defaults.revision, single.type === "" ? "" : Defaults.defaultFor(single.type))
                onChosen: v => Defaults.setFor(single.type, v)
            }
            Btn { text: qsTr("Choose…"); onClicked: pick.open() }
        }
        SetLink { page: "windows"; icon: "ui:windows-app"; title: qsTr("Windows programs"); note: qsTr("How .exe and .msi files are opened") }
    }
    FilePicker { id: pick; title: qsTr("Choose a file"); onPicked: file => single.type = Defaults.typeOf(file) }
}
