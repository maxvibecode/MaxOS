import QtQuick
import MaxOS

// A few choices side by side
Rectangle {
    id: root
    property var options: []
    property var value
    signal chosen(var value)
    implicitHeight: 34
    implicitWidth: row.implicitWidth + 6
    radius: Theme.radiusM
    color: Theme.field
    border { width: 1; color: Theme.line }
    Row {
        id: row
        anchors.centerIn: parent
        spacing: 2
        Repeater {
            model: root.options
            Tap {
                id: item
                required property var modelData
                readonly property bool on: (modelData.value ?? modelData) === root.value
                label: modelData.text ?? modelData
                height: root.height - 6
                width: content.implicitWidth + 24
                ringRadius: Theme.radiusS
                onClicked: root.chosen(modelData.value ?? modelData)
                Accessible.role: Accessible.RadioButton
                Accessible.checked: on
                Rectangle {
                    anchors.fill: parent
                    radius: Math.max(0, Theme.radiusM - 3)
                    color: item.on ? Theme.accent : item.hovered ? Theme.cardHover : "transparent"
                    Behavior on color { ColorAnimation { duration: Theme.ms(110) } }
                }
                Row {
                    id: content
                    anchors.centerIn: parent
                    spacing: 7
                    Icon {
                        visible: !!item.modelData.icon
                        name: item.modelData.icon ?? ""
                        size: 16
                        color: item.on ? Theme.onAccent : Theme.textDim
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    Txt { text: item.label; color: item.on ? Theme.onAccent : Theme.text; font.weight: Font.Medium; anchors.verticalCenter: parent.verticalCenter }
                }
            }
        }
    }
}
