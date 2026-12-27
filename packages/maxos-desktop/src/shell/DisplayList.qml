import QtQuick
import MaxOS

Column {
    padding: 16
    spacing: 8
    Repeater {
        model: [
            { id: "internal", icon: "ui:laptop", text: qsTr("Only the first display") },
            { id: "mirror", icon: "ui:copy", text: qsTr("Same picture on all") },
            { id: "extend", icon: "ui:monitors", text: qsTr("Extend the desktop") },
            { id: "external", icon: "ui:monitor", text: qsTr("Only the second display") },
        ]
        Btn {
            required property var modelData
            width: parent.width - 32
            implicitHeight: 48
            icon: modelData.icon
            text: modelData.text
            onClicked: { Ctl.close(); Displays.project(modelData.id) }
        }
    }
}
