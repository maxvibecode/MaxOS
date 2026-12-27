import QtQuick
import MaxOS

Scroll {
    id: root
    pad: 16
    spacing: 6
    Txt { text: qsTr("Play sound on"); dim: true; strong: true; px: Theme.fontSize - 1 }
    Repeater {
        model: Rows { key: "index"; list: Audio.outputs }
        Tap {
            id: out
            required property var modelData
            width: parent.width
            height: 44
            label: modelData.name
            onClicked: Audio.setOutput(modelData.index)
            Rectangle { anchors.fill: parent; radius: Theme.radiusM; color: out.modelData.active ? Theme.cardHover : out.hovered ? Theme.card : "transparent" }
            Icon { x: 12; anchors.verticalCenter: parent.verticalCenter; name: out.modelData.icon === "headphone" || out.modelData.icon === "headset" ? "ui:headphones" : "ui:speaker"; size: 20; color: out.modelData.active ? Theme.accent : Theme.textDim }
            Txt { x: 46; width: parent.width - 80; anchors.verticalCenter: parent.verticalCenter; text: out.modelData.name }
            Icon { visible: out.modelData.active; anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter } name: "ui:check"; size: 16; color: Theme.accent }
        }
    }
    Txt { visible: Audio.streams.length > 0; topPadding: 12; text: qsTr("Programs"); dim: true; strong: true; px: Theme.fontSize - 1 }
    Repeater {
        model: Rows { key: "index"; list: Audio.streams }
        Row {
            id: stream
            required property var modelData
            width: parent.width
            height: 46
            spacing: 12
            Icon { size: 26; anchors.verticalCenter: parent.verticalCenter; name: stream.modelData.icon; fallback: "ui:music"; color: Theme.textDim }
            Column {
                width: parent.width - 40
                anchors.verticalCenter: parent.verticalCenter
                Txt { width: parent.width; text: stream.modelData.name; px: Theme.fontSize - 1 }
                Bar { width: parent.width; implicitHeight: 24; label: stream.modelData.name; value: stream.modelData.muted ? 0 : stream.modelData.volume; onMoved: v => Audio.setStreamVolume(stream.modelData.index, v) }
            }
        }
    }
    Txt { topPadding: 12; text: qsTr("Microphone"); dim: true; strong: true; px: Theme.fontSize - 1 }
    Row {
        width: parent.width
        spacing: 6
        Btn { kind: "subtle"; px: 15; implicitHeight: 30; icon: Audio.micMuted ? "ui:mic-off" : "ui:mic"; onClicked: Audio.micMuted = !Audio.micMuted }
        Bar { width: parent.width - 42; anchors.verticalCenter: parent.verticalCenter; label: qsTr("Microphone"); value: Audio.micMuted ? 0 : Audio.micVolume; onMoved: v => Audio.micVolume = v }
    }
}
