import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Performance")
    note: Theme.profileSetting === "auto" ? qsTr("MaxOS chose what fits this computer. You can change it at any time.") : qsTr("You chose this yourself. MaxOS can also pick what fits this computer.")
    property var memory: SysInfo.memoryNow()
    Timer { interval: 2000; running: root.visible; repeat: true; onTriggered: root.memory = SysInfo.memoryNow() }
    component Profile: Tap {
        id: card
        property string kind
        property string icon
        property string text
        property string note
        readonly property bool on: Theme.profile === kind
        width: (parent.width - 28) / 3
        height: 178
        label: text
        ringRadius: Theme.radius
        onClicked: Theme.setProfile(kind)
        Rectangle { anchors.fill: parent; radius: Theme.radius; color: card.hovered ? Theme.cardHover : Theme.card; border { width: card.on ? 2 : 1; color: card.on ? Theme.accent : Theme.line } }
        Icon { x: 18; y: 18; name: card.icon; size: 28; color: card.on ? Theme.accent : Theme.textDim }
        Rectangle { visible: card.on; anchors { right: parent.right; top: parent.top; margins: 15 } width: 22; height: 22; radius: 11; color: Theme.accent; Icon { anchors.centerIn: parent; name: "ui:check"; size: 14; color: Theme.onAccent } }
        Column {
            x: 18
            y: 60
            width: parent.width - 36
            spacing: 5
            Txt { text: card.text; strong: true; px: Theme.fontSize + 3 }
            Txt { width: parent.width; text: card.note; dim: true; px: Theme.fontSize - 1; wrapMode: Text.WordWrap; elide: Text.ElideNone; lineHeight: 1.15 }
        }
    }
    Row {
        width: parent.width
        spacing: 14
        Profile { kind: "full"; icon: "ui:sparkles"; text: qsTr("Full"); note: qsTr("Live blur, shadows and smooth motion. For a computer with a good graphics chip.") }
        Profile { kind: "balanced"; icon: "ui:gauge"; text: qsTr("Balanced"); note: qsTr("Glass over the wallpaper and motion, with less work for the graphics chip.") }
        Profile { kind: "lite"; icon: "ui:leaf"; text: qsTr("Lite"); note: qsTr("No blur and no motion. For older computers and little memory.") }
    }
    SetGroup {
        SetSwitch { icon: "ui:wrench"; title: qsTr("Let MaxOS choose"); note: qsTr("Picks the profile from memory, processor and graphics at every start"); on: Theme.profileSetting === "auto"; onToggled: v => Theme.setProfile(v ? "auto" : Theme.profile) }
        Line {
            icon: Theme.waits ? "ui:sparkles" : "ui:info"
            title: Theme.waits ? qsTr("One step is left") : qsTr("Switching between Lite and the others")
            note: Theme.waits ? qsTr("Glass and blur appear when you sign in the next time.") : qsTr("Motion changes at once. Glass, and the full saving in memory, come when you sign in the next time.")
            Btn { visible: Theme.waits; text: qsTr("Sign out"); onClicked: Apps.run(["maxos-shell", "do", "power"]) }
        }
    }
    SetGroup {
        title: qsTr("Memory right now")
        Item {
            width: parent.width
            height: 82
            Column {
                x: 18
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - 36
                spacing: 11
                Item {
                    width: parent.width
                    height: 20
                    Txt { text: qsTr("%1 MB in use").arg(root.memory.used); strong: true }
                    Txt { anchors.right: parent.right; text: qsTr("%1 MB in total").arg(root.memory.total); dim: true }
                }
                Progress { width: parent.width; implicitHeight: 9; part: root.memory.used / root.memory.total }
            }
        }
        Line { icon: "ui:activity"; title: qsTr("Task Manager"); note: qsTr("See what uses memory and processor"); link: true; onClicked: Apps.launch("org.maxos.TaskManager") }
        SetLink { page: "startup"; icon: "ui:bolt"; title: qsTr("Startup apps"); note: qsTr("Fewer apps at sign-in means a quicker start") }
    }
}
