import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Storage")
    property var waste: []
    readonly property real total: waste.filter(w => w.on).reduce((sum, w) => sum + w.size, 0)
    SetGroup {
        title: qsTr("Drives")
        Repeater {
            model: Drives.list
            Item {
                id: drive
                required property var modelData
                readonly property real used: 1 - modelData.free / Math.max(1, modelData.total)
                width: parent.width
                height: 86
                Icon { id: mark; x: 18; anchors.verticalCenter: parent.verticalCenter; name: drive.modelData.removable ? "ui:drive-usb" : "ui:disk"; size: 26; color: Theme.textDim }
                Column {
                    anchors { left: mark.right; leftMargin: 18; right: open.left; rightMargin: 20; verticalCenter: parent.verticalCenter }
                    spacing: 7
                    Item {
                        width: parent.width
                        height: 20
                        Txt { text: drive.modelData.name; strong: true }
                        Txt { anchors.right: parent.right; dim: true; text: qsTr("%1 free of %2").arg(Drives.size(drive.modelData.free)).arg(Drives.size(drive.modelData.total)) }
                    }
                    Progress { width: parent.width; implicitHeight: 8; part: drive.used; ink: drive.used > 0.92 && drive.modelData.free > 0 ? Theme.danger : Theme.accent }
                    Txt { width: parent.width; dim: true; px: Theme.fontSize - 2; text: [drive.modelData.model, drive.modelData.type.toUpperCase(), drive.modelData.device].filter(t => t).join("  ·  ") }
                }
                Btn { id: open; anchors { right: parent.right; rightMargin: 18; verticalCenter: parent.verticalCenter } text: qsTr("Open"); onClicked: Apps.run(["maxos-files", drive.modelData.path]) }
                Rectangle { visible: drive.y + drive.height < drive.parent.height - 2; anchors { bottom: parent.bottom; left: parent.left; right: parent.right; margins: 18; bottomMargin: 0 } height: 1; color: Theme.line; opacity: 0.6 }
            }
        }
    }
    SetGroup {
        title: qsTr("Clean up")
        note: qsTr("Things that are safe to remove. Your own files are never in this list, only what you put into the trash.")
        Line { visible: scan.running; height: visible ? implicitHeight : 0; icon: "ui:search"; title: qsTr("Looking…"); Busy { size: 20 } }
        Repeater {
            model: root.waste
            Line {
                id: item
                required property var modelData
                required property int index
                icon: modelData.icon
                title: modelData.title
                note: modelData.note
                Txt { anchors.verticalCenter: parent.verticalCenter; text: Drives.size(item.modelData.size); dim: true }
                Toggle { anchors.verticalCenter: parent.verticalCenter; label: item.title; on: item.modelData.on; onToggled: v => { const l = [...root.waste]; l[item.index] = Object.assign({}, item.modelData, { on: v }); root.waste = l } }
            }
        }
        Line {
            icon: "ui:trash"
            title: root.total > 0 ? qsTr("%1 can be freed").arg(Drives.size(root.total)) : qsTr("Nothing to remove")
            Btn { text: qsTr("Clean up"); kind: "primary"; enabled: root.total > 0 && !scan.running; busy: clean.running; onClicked: sure.open() }
        }
    }
    SetGroup {
        Line { icon: "ui:wrench"; title: qsTr("Disks"); note: qsTr("Format, partition and check drives"); link: true; onClicked: Apps.launch("org.maxos.Disks") }
        SetLink { page: "restore"; icon: "ui:history"; title: qsTr("Restore points"); note: qsTr("Older ones are removed by themselves when space gets low") }
    }
    Ask {
        id: sure
        icon: "ui:trash"
        title: qsTr("Remove %1?").arg(Drives.size(root.total))
        text: qsTr("This cannot be undone:") + "\n" + root.waste.filter(w => w.on && w.size > 0).map(w => "•  " + w.title + " (" + Drives.size(w.size) + ")").join("\n")
        accept: qsTr("Remove")
        danger: true
        onAccepted: clean.run(["maxos-cleanup", "--remove"].concat(root.waste.filter(w => w.on && w.size > 0).map(w => w.id)))
    }
    Job { id: scan; auto: true; command: ["maxos-cleanup", "--json"]; onFinished: (code, output) => { try { root.waste = JSON.parse(output) } catch (e) { root.waste = [] } } }
    Job { id: clean; onFinished: { Drives.refresh(); scan.run() } }
}
