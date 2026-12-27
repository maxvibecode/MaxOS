import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Animations and sounds")
    SetGroup {
        title: qsTr("Motion")
        note: Theme.profile === "lite" ? qsTr("Lite mode has no motion, to stay quick on this computer.") : ""
        SetSwitch { look: "animations.enabled"; def: true; icon: "ui:sparkles"; title: qsTr("Animate windows and menus") }
        SetBar { look: "animations.speed"; def: 1; factor: 100; from: 50; to: 200; step: 5; icon: "ui:gauge"; title: qsTr("Speed"); low: qsTr("Calm"); high: qsTr("Quick"); opacity: Theme.animations ? 1 : 0.5 }
        Item {
            width: parent.width
            height: 74
            Rectangle { id: ball; y: 22; x: 24; width: 46; height: 30; radius: Theme.radiusM; gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0; color: Theme.accent } GradientStop { position: 1; color: Theme.accent2 } } }
            SequentialAnimation {
                running: Theme.animations && root.visible
                loops: 6
                NumberAnimation { target: ball; property: "x"; to: root.width > 700 ? 560 : 340; duration: Math.max(1, Theme.ms(420)); easing.type: Easing.InOutCubic }
                PauseAnimation { duration: 700 }
                NumberAnimation { target: ball; property: "x"; to: 24; duration: Math.max(1, Theme.ms(420)); easing.type: Easing.InOutCubic }
                PauseAnimation { duration: 700 }
            }
        }
    }
    SetGroup {
        title: qsTr("Sounds")
        SetSwitch { pref: "sounds.on"; def: true; icon: "ui:volume-3"; title: qsTr("Play sounds"); note: qsTr("For messages, warnings and signing in") }
        SetChoice { look: "sounds"; def: "MaxOS"; icon: "ui:music"; title: qsTr("Sound theme"); options: Look.soundThemes() }
        Line {
            icon: "ui:play"
            title: qsTr("Listen")
            Repeater {
                model: [{ id: "desktop-login", text: qsTr("Sign in") }, { id: "message-new-instant", text: qsTr("Message") }, { id: "dialog-warning", text: qsTr("Warning") }, { id: "device-added", text: qsTr("Device") }, { id: "trash-empty", text: qsTr("Trash") }]
                Btn { required property var modelData; text: modelData.text; onClicked: Sounds.play(modelData.id) }
            }
        }
    }
}
