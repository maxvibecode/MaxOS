import QtQuick
import MaxOS

// A shortcut, drawn as keys. Takes the text of Shortcuts.shown().
Row {
    id: root
    property string keys
    property int px: Theme.fontSize - 2
    spacing: 4
    Repeater {
        model: root.keys === "" ? [] : root.keys.split(" + ")
        Rectangle {
            id: cap
            required property string modelData
            width: Math.max(height, name.implicitWidth + 12)
            height: root.px + 11
            radius: Theme.radiusS - 1
            color: Theme.cardHover
            border { width: 1; color: Theme.line }
            Txt { id: name; anchors.centerIn: parent; text: cap.modelData; px: root.px; font.weight: Font.Medium }
        }
    }
}
