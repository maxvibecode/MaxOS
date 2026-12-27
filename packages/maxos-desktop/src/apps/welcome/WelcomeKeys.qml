import QtQuick
import MaxOS

WelcomePage {
    title: qsTr("Good to know")
    note: qsTr("The keys you know do the same here.")
    Grid {
        id: grid
        width: parent.width
        columns: 2
        columnSpacing: 14
        rowSpacing: 8
        Repeater {
            model: [
                { icon: "ui:apps", text: qsTr("Start menu, then type to search"), id: "start" },
                { icon: "ui:folder", text: qsTr("Files"), id: "files" },
                { icon: "ui:snap", text: qsTr("Window to the left half"), id: "left" },
                { icon: "ui:windows", text: qsTr("All windows and desktops"), id: "tasks" },
                { icon: "ui:clipboard", text: qsTr("Everything you copied"), id: "clipboard" },
                { icon: "ui:screenshot", text: qsTr("Capture part of the screen"), id: "shotarea" },
                { icon: "ui:activity", text: qsTr("Task Manager"), id: "taskmanager" },
                { icon: "ui:lock", text: qsTr("Lock the computer"), id: "lock" },
                { icon: "ui:emoji", text: qsTr("Emoji and symbols"), id: "emoji" },
                { icon: "ui:keyboard", text: qsTr("All shortcuts"), id: "keys" },
            ]
            Rectangle {
                id: cell
                required property var modelData
                width: (grid.width - 14) / 2
                height: 46
                radius: Theme.radiusM
                color: Theme.card
                border { width: 1; color: Theme.line }
                Icon { id: mark; x: 15; anchors.verticalCenter: parent.verticalCenter; name: cell.modelData.icon; size: 20; color: Theme.textDim }
                Txt { anchors { left: mark.right; leftMargin: 13; right: caps.left; rightMargin: 8; verticalCenter: parent.verticalCenter } text: cell.modelData.text }
                KeyCaps { id: caps; anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter } keys: Shortcuts.shownFor(cell.modelData.id) }
            }
        }
    }
    SetGroup {
        Line { icon: "ui:terminal"; title: qsTr("One terminal"); note: qsTr("It understands Bash, PowerShell and Command Prompt: dir or ls, ipconfig or ip a, copy or cp."); Btn { text: qsTr("Open Terminal"); onClicked: Apps.launch("org.maxos.Terminal") } }
    }
}
