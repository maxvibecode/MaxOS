import QtQuick
import MaxOS

Item {
    id: root
    property real part: 0
    property string doing: qsTr("Preparing the drive")
    property string problem
    property double began: Date.now()
    property int rest: -1
    property int tip: 0
    readonly property var tips: [
        { icon: "ui:windows-app", title: qsTr("Your Windows programs come along"), text: qsTr("Double-click an .exe or .msi file and it installs, with its own entry in the Start menu.") },
        { icon: "ui:terminal", title: qsTr("One terminal for everything"), text: qsTr("dir or ls, ipconfig or ip a, Get-Process or ps: the terminal understands all of them.") },
        { icon: "ui:layout", title: qsTr("Windows side by side"), text: qsTr("Drag a window to an edge of the screen, or press the Windows key with an arrow key.") },
        { icon: "ui:palette", title: qsTr("Make it yours"), text: qsTr("Colors, glass, corners, fonts, the taskbar: Settings changes them all, and one file keeps your whole look.") },
        { icon: "ui:history", title: qsTr("A way back"), text: qsTr("If an update ever causes trouble, choose “Go back to an earlier state” in the boot menu.") },
    ]
    Timer { interval: 9000; running: root.problem === ""; repeat: true; onTriggered: root.tip = (root.tip + 1) % root.tips.length }
    Timer { interval: 1000; running: root.problem === ""; repeat: true; onTriggered: { const s = (Date.now() - root.began) / 1000; root.rest = root.part > 0.12 ? Math.ceil(s * (1 - root.part) / root.part) : -1 } }
    Job {
        id: work
        command: ["systemd-inhibit", "--what=sleep:idle:handle-lid-switch", "--who=MaxOS", "--why=Installing MaxOS", "pkexec", "/usr/bin/maxos-install", "run", "-"]
        onLine: text => {
            try {
                const now = JSON.parse(text)
                if (now.error)
                    root.problem = now.error
                if (now.part !== undefined) {
                    root.part = now.part
                    root.doing = now.text
                }
            } catch (e) { }
        }
        onFinished: code => {
            if (code === 0 && root.problem === "")
                InstallPlan.step = 5
            else if (root.problem === "")
                root.problem = qsTr("The installer stopped without saying why.")
        }
    }
    Component.onCompleted: work.run(work.command, InstallPlan.wish())

    Column {
        visible: root.problem === ""
        anchors.centerIn: parent
        width: Math.min(560, parent.width - 80)
        spacing: 34
        Item {
            width: parent.width
            height: 190
            Rectangle {
                id: disc
                anchors { horizontalCenter: parent.horizontalCenter; top: parent.top }
                width: 76
                height: 76
                radius: 24
                color: Theme.alpha(Theme.accent, 0.16)
                Icon { anchors.centerIn: parent; name: root.tips[root.tip].icon; size: 36; color: Theme.accent }
            }
            Column {
                id: message
                anchors { top: disc.bottom; topMargin: 22; left: parent.left; right: parent.right }
                spacing: 8
                Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: root.tips[root.tip].title; px: 21; font.weight: Font.DemiBold }
                Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: root.tips[root.tip].text; dim: true; wrapMode: Text.WordWrap; elide: Text.ElideNone; px: Theme.fontSize + 1; lineHeight: 1.2 }
            }
        }
        Column {
            width: parent.width
            spacing: 12
            Progress { width: parent.width; implicitHeight: 8; part: root.part }
            Item {
                width: parent.width
                height: 20
                Txt { text: root.doing + "…"; font.weight: Font.Medium }
                Txt { anchors.right: parent.right; dim: true; text: root.rest < 0 ? "" : root.rest > 90 ? qsTr("About %n minute(s) left", "", Math.round(root.rest / 60)) : qsTr("Less than two minutes left") }
            }
        }
    }
    Column {
        visible: root.problem !== ""
        anchors.centerIn: parent
        width: Math.min(560, parent.width - 80)
        spacing: 16
        Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "ui:error"; size: 52; color: Theme.danger }
        Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: qsTr("MaxOS could not be installed"); px: 24; font.weight: Font.DemiBold }
        Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: root.problem; dim: true; wrapMode: Text.WordWrap; elide: Text.ElideNone; px: Theme.fontSize + 1 }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: 10
            Btn { text: qsTr("Show the log"); icon: "ui:document"; onClicked: Apps.run(["maxos-open", "/var/log/maxos-install.log"]) }
            Btn { kind: "primary"; text: qsTr("Try again"); onClicked: { InstallPlan.loaded = false; InstallPlan.step = 1 } }
        }
    }
}
