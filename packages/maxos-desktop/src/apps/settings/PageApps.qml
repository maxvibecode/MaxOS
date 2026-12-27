import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Installed apps")
    note: qsTr("Apps of every kind, from MaxOS, Flatpak, AppImage and Windows, in one list.")
    heading: Btn { kind: "primary"; icon: "ui:store"; text: qsTr("Get more apps"); onClicked: Apps.launch("org.maxos.Store") }
    readonly property var all: (Apps.revision, Apps.list())
    property string kind: ""
    property string wanted: "" // the App Store asks about this one right away
    onWantedChanged: ask()
    Component.onCompleted: ask()
    function ask() {
        const app = all.find(a => a.id === wanted)
        if (app && !gone.shown) {
            gone.app = app
            gone.open()
        }
    }
    readonly property var shown: all.filter(a => (find.text === "" || (a.name + " " + a.comment).toLowerCase().includes(find.text.toLowerCase())) && (kind === "" || a.source === kind))
    Row {
        width: parent.width
        spacing: 12
        Field { id: find; width: Math.min(300, parent.width * 0.4); icon: "ui:search"; hint: qsTr("Search this list"); clearable: true }
        Segments { value: root.kind; options: [{ value: "", text: qsTr("All") }, { value: "system", text: "MaxOS" }, { value: "flatpak", text: "Flatpak" }, { value: "appimage", text: "AppImage" }, { value: "windows", text: "Windows" }]; onChosen: v => root.kind = v }
    }
    SetGroup {
        Line { visible: root.shown.length === 0; height: visible ? implicitHeight : 0; icon: "ui:search"; title: qsTr("No app found") }
        Repeater {
            model: root.shown
            Item {
                id: row
                required property var modelData
                width: parent.width
                height: 60
                Icon { id: mark; x: 16; anchors.verticalCenter: parent.verticalCenter; name: row.modelData.icon; fallback: "org.maxos.App"; size: 34 }
                Column {
                    anchors { left: mark.right; leftMargin: 15; right: tools.left; rightMargin: 14; verticalCenter: parent.verticalCenter }
                    spacing: 2
                    Txt { width: parent.width; text: row.modelData.name; font.weight: Font.Medium }
                    Txt { width: parent.width; text: row.modelData.comment; dim: true; px: Theme.fontSize - 1 }
                }
                Row {
                    id: tools
                    anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter }
                    spacing: 6
                    Txt { visible: row.modelData.source !== "system"; anchors.verticalCenter: parent.verticalCenter; rightPadding: 6; dim: true; px: Theme.fontSize - 1; text: ({ flatpak: "Flatpak", appimage: "AppImage", windows: "Windows" })[row.modelData.source] ?? "" }
                    Btn { kind: "subtle"; icon: "ui:external"; tip: qsTr("Open"); onClicked: Apps.launch(row.modelData.id) }
                    Btn { kind: "subtle"; icon: "ui:trash"; tip: row.modelData.id.startsWith("org.maxos.") ? qsTr("Part of MaxOS") : qsTr("Remove"); enabled: !row.modelData.id.startsWith("org.maxos."); onClicked: { gone.app = row.modelData; gone.open() } }
                }
                Rectangle { visible: row.y + row.height < row.parent.height - 2; anchors { bottom: parent.bottom; left: parent.left; right: parent.right; leftMargin: 66; rightMargin: 16 } height: 1; color: Theme.line; opacity: 0.6 }
            }
        }
    }
    Ask {
        id: gone
        property var app: null
        icon: "ui:trash"
        danger: true
        stays: true
        title: qsTr("Remove %1?").arg(app?.name ?? "")
        text: app?.source === "windows" ? qsTr("Its own uninstaller does the work and may ask you something. Files you made with it stay.")
            : app?.source === "appimage" ? qsTr("Files you made with it stay.") : qsTr("The app is removed from this computer for everyone. Files you made with it stay.")
        accept: qsTr("Remove")
        onAccepted: { busy = true; remove.run(["app", "remove", "--yes", "--quiet", app.id]) }
    }
    Job { id: remove; onFinished: (code, output, error) => { gone.busy = false; if (code === 0) gone.close(); else gone.error = error || output || qsTr("The app could not be removed.") } }
}
