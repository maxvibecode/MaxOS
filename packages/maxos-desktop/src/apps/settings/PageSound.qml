import QtQuick
import MaxOS

SetPage {
    title: qsTr("Sound")
    note: Audio.available ? "" : qsTr("No speakers or headphones were found.")
    component Device: Tap {
        id: row
        property var info
        property string mark
        signal picked()
        width: parent ? parent.width : 400
        height: 50
        label: info.name
        onClicked: picked()
        Rectangle { anchors { fill: parent; margins: 3 } radius: Math.max(0, Theme.radius - 4); color: row.hovered ? Theme.cardHover : "transparent" }
        Icon { x: 18; anchors.verticalCenter: parent.verticalCenter; name: row.mark; size: 21; color: row.info.active ? Theme.accent : Theme.textDim }
        Txt { x: 55; width: parent.width - 110; anchors.verticalCenter: parent.verticalCenter; text: row.info.name; font.weight: row.info.active ? Font.DemiBold : Font.Normal }
        Icon { visible: row.info.active; anchors { right: parent.right; rightMargin: 20; verticalCenter: parent.verticalCenter } name: "ui:check"; size: 18; color: Theme.accent }
    }
    SetGroup {
        title: qsTr("Output")
        Line {
            icon: "ui:volume-" + (Audio.muted ? 0 : Math.min(3, Math.ceil(Audio.volume / 34)))
            title: qsTr("Volume")
            Bar { width: 280; anchors.verticalCenter: parent.verticalCenter; label: qsTr("Volume"); value: Audio.volume; onMoved: v => Audio.volume = v; onReleased: Sounds.play("audio-volume-change"); showValue: true }
            Btn { kind: "subtle"; icon: Audio.muted ? "ui:volume-0" : "ui:volume-3"; tip: Audio.muted ? qsTr("Sound on") : qsTr("Mute"); onClicked: Audio.muted = !Audio.muted }
        }
        Repeater { model: Rows { key: "index"; list: Audio.outputs } Device { required property var modelData; info: modelData; mark: modelData.icon === "headphone" || modelData.icon === "headset" ? "ui:headphones" : "ui:speaker"; onPicked: Audio.setOutput(modelData.index) } }
    }
    SetGroup {
        title: qsTr("Microphone")
        visible: Audio.inputs.length > 0
        Line {
            icon: Audio.micMuted ? "ui:mic-off" : "ui:mic"
            title: qsTr("Level")
            Bar { width: 280; anchors.verticalCenter: parent.verticalCenter; label: qsTr("Microphone level"); value: Audio.micVolume; onMoved: v => Audio.micVolume = v; showValue: true }
            Btn { kind: "subtle"; icon: Audio.micMuted ? "ui:mic-off" : "ui:mic"; tip: Audio.micMuted ? qsTr("Microphone on") : qsTr("Mute"); onClicked: Audio.micMuted = !Audio.micMuted }
        }
        Repeater { model: Rows { key: "index"; list: Audio.inputs } Device { required property var modelData; info: modelData; mark: "ui:mic"; onPicked: Audio.setInput(modelData.index) } }
    }
    SetGroup {
        title: qsTr("Apps playing sound")
        Line { visible: Audio.streams.length === 0; height: visible ? implicitHeight : 0; icon: "ui:music"; title: qsTr("Nothing is playing"); note: qsTr("Apps appear here while they play sound, each with its own volume.") }
        Repeater {
            model: Rows { key: "index"; list: Audio.streams }
            Line {
                id: stream
                required property var modelData
                icon: "ui:music"
                title: modelData.name
                Bar { width: 280; anchors.verticalCenter: parent.verticalCenter; label: stream.modelData.name; value: stream.modelData.volume; onMoved: v => Audio.setStreamVolume(stream.modelData.index, v); showValue: true }
                Btn { kind: "subtle"; icon: stream.modelData.muted ? "ui:volume-0" : "ui:volume-3"; onClicked: Audio.setStreamMuted(stream.modelData.index, !stream.modelData.muted) }
            }
        }
    }
    SetGroup {
        SetLink { page: "animations"; icon: "ui:bell"; title: qsTr("System sounds"); note: qsTr("Choose or switch off the sounds of MaxOS") }
    }
}
