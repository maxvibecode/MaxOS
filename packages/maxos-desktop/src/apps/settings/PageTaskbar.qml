import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Taskbar")
    SetGroup {
        title: qsTr("Position")
        plain: true
        Row {
            width: parent.width
            spacing: 14
            Repeater {
                model: [{ id: "bottom", text: qsTr("Bottom") }, { id: "top", text: qsTr("Top") }, { id: "left", text: qsTr("Left") }, { id: "right", text: qsTr("Right") }]
                Tap {
                    id: place
                    required property var modelData
                    readonly property bool on: Theme.barPosition === modelData.id
                    readonly property bool upright: modelData.id === "left" || modelData.id === "right"
                    width: Math.min(190, (parent.width - 42) / 4)
                    height: width * 0.6 + 32
                    label: modelData.text
                    onClicked: Theme.set("taskbar.position", modelData.id)
                    Picture { id: view; width: parent.width; height: parent.width * 0.6; radius: Theme.radiusM; source: Theme.wallpaper }
                    Rectangle {
                        width: place.upright ? 11 : view.width - 14
                        height: place.upright ? view.height - 14 : 11
                        x: place.modelData.id === "right" ? view.width - width - 7 : 7
                        y: place.modelData.id === "bottom" ? view.height - height - 7 : 7
                        radius: 4
                        color: Theme.alpha(Theme.solid, 0.85)
                        border { width: 1; color: Theme.line }
                        Grid {
                            columns: place.upright ? 1 : 4
                            spacing: 4
                            x: Theme.barAlign === "center" || place.upright ? (parent.width - width) / 2 : 5
                            y: Theme.barAlign === "center" || !place.upright ? (parent.height - height) / 2 : 5
                            Repeater { model: 4; Rectangle { required property int index; width: 5; height: 5; radius: 1.5; color: index === 0 ? Theme.accent : Theme.textDim } }
                        }
                    }
                    Rectangle { anchors { fill: view; margins: -3 } visible: place.on || place.hovered; radius: Theme.radiusM + 3; color: "transparent"; border { width: 2; color: place.on ? Theme.accent : Theme.textFaint } }
                    Txt { anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter } text: place.modelData.text; font.weight: place.on ? Font.DemiBold : Font.Normal }
                }
            }
        }
    }
    SetGroup {
        title: qsTr("Look")
        SetBar { look: "taskbar.size"; def: 52; from: 36; to: 76; step: 2; icon: "ui:taskbar"; title: qsTr("Size"); low: qsTr("Small"); high: qsTr("Large") }
        SetSegments { look: "taskbar.align"; def: "center"; icon: "ui:layout"; title: qsTr("Start button and apps"); options: [{ value: "center", text: qsTr("Center") }, { value: "start", text: qsTr("At the edge") }] }
        SetSwitch { look: "taskbar.floating"; def: true; icon: "ui:sparkles"; title: qsTr("Float above the edge"); note: qsTr("Leaves a small gap around the taskbar and rounds its corners") }
        SetSwitch { look: "taskbar.labels"; icon: "ui:text"; title: qsTr("Show window titles"); note: qsTr("Every window gets its own button with its name") }
        SetSwitch { look: "taskbar.autohide"; icon: "ui:eye-off"; title: qsTr("Hide until it is needed"); note: qsTr("Move the pointer to the edge of the screen to see it") }
    }
    SetGroup {
        title: qsTr("What it shows")
        SetSwitch { pref: "taskbar.taskview"; def: true; icon: "ui:windows"; title: qsTr("Task view button") }
        SetSwitch { pref: "taskbar.pager"; def: true; icon: "ui:desktop"; title: qsTr("Desktops"); note: qsTr("Small marks to switch between desktops") }
        SetSwitch { pref: "taskbar.allDesktops"; icon: "ui:windows"; title: qsTr("Windows of all desktops"); note: qsTr("Otherwise only windows of the current desktop") }
        SetSwitch { pref: "taskbar.allDisplays"; def: true; icon: "ui:monitors"; title: qsTr("On every display") }
        SetChoice { pref: "taskbar.trayIcons"; def: 4; room: 130; icon: "ui:more"; title: qsTr("Tray icons before the rest is folded away"); options: [0, 2, 4, 6, 8, 12].map(n => ({ value: n, text: String(n) })) }
    }
    SetGroup {
        title: qsTr("Clock")
        SetSegments { look: "taskbar.clock24"; def: Theme.clock24; icon: "ui:clock"; title: qsTr("Time"); options: [{ value: true, text: "15:30" }, { value: false, text: "3:30 PM" }] }
        SetSwitch { look: "taskbar.seconds"; icon: "ui:history"; title: qsTr("Show seconds"); note: qsTr("Wakes the computer every second") }
    }
}
