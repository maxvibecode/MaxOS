import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("About")
    readonly property var facts: [
        { icon: "ui:computer", title: qsTr("Computer"), text: SysInfo.model },
        { icon: "ui:cpu", title: qsTr("Processor"), text: SysInfo.cpu + (SysInfo.cores ? "  ·  " + qsTr("%n thread(s)", "", SysInfo.cores) : "") },
        { icon: "ui:memory", title: qsTr("Memory"), text: Math.round(SysInfo.memory * 10) / 10 + " GB" },
        { icon: "ui:gpu", title: qsTr("Graphics"), text: SysInfo.gpus.join("\n") || qsTr("Not known") },
        { icon: "ui:disk", title: qsTr("Storage"), text: Drives.list.filter(d => d.system).map(d => qsTr("%1 free of %2").arg(Drives.size(d.free)).arg(Drives.size(d.total))).join("") },
        { icon: "ui:shield-check", title: qsTr("Startup"), text: SysInfo.firmware },
        { icon: "ui:lock", title: qsTr("Disk encryption"), text: SysInfo.encrypted ? qsTr("On") : qsTr("Off") },
        { icon: "ui:package", title: qsTr("Built on"), text: SysInfo.base },
        { icon: "ui:code", title: qsTr("Kernel"), text: "Linux " + SysInfo.kernel },
        { icon: "ui:clock", title: qsTr("Running for"), text: SysInfo.uptime() },
    ]
    Item {
        width: parent.width
        height: 118
        Icon { id: logo; anchors.verticalCenter: parent.verticalCenter; name: "maxos"; size: 92 }
        Column {
            anchors { left: logo.right; leftMargin: 26; verticalCenter: parent.verticalCenter }
            spacing: 3
            Txt { text: SysInfo.os; px: Theme.fontSize + 19; strong: true }
            Txt { text: qsTr("Version %1").arg(SysInfo.version); dim: true; px: Theme.fontSize + 1 }
        }
    }
    SetGroup {
        Line {
            icon: "ui:tag"
            title: qsTr("Name of this computer")
            note: qsTr("Other devices in your network see it")
            Field { id: name; width: 230; text: Session.hostName; anchors.verticalCenter: parent.verticalCenter; onAccepted: SysInfo.rename(text) }
            Btn { text: qsTr("Rename"); enabled: name.text !== "" && name.text !== Session.hostName; onClicked: SysInfo.rename(name.text) }
        }
    }
    SetGroup {
        Repeater {
            model: root.facts
            Line {
                id: fact
                required property var modelData
                icon: modelData.icon
                title: modelData.title
                implicitHeight: Math.max(46, value.implicitHeight + 20)
                Txt { id: value; anchors.verticalCenter: parent.verticalCenter; text: fact.modelData.text; dim: true; elide: Text.ElideNone; horizontalAlignment: Text.AlignRight }
            }
        }
        Line { icon: "ui:copy"; title: qsTr("Copy all of this"); note: qsTr("Useful when you ask someone for help"); Btn { text: qsTr("Copy"); onClicked: Clipboard.put("MaxOS " + SysInfo.version + "\n" + root.facts.map(f => f.title + ": " + f.text.replace("\n", ", ")).join("\n")) } }
    }
    SetGroup {
        Line { icon: "ui:book"; title: qsTr("Licenses"); note: qsTr("MaxOS is free software, made of the work of many people"); link: true; onClicked: Apps.run(["maxos-files", "/usr/share/doc"]) }
        Line { icon: "ui:star"; title: qsTr("Welcome tour"); note: qsTr("A short look at where everything is"); link: true; onClicked: Apps.launch("org.maxos.Welcome") }
    }
    Connections { target: SysInfo; function onFailed(message) { oops.text = message; oops.open() } }
    Ask { id: oops; title: qsTr("The name was not changed"); cancel: "" }
}
