import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Power and battery")
    readonly property var minutes: [1, 2, 3, 5, 10, 15, 20, 30, 45, 60, 120, 180].map(m => ({ value: m, text: m < 60 ? qsTr("%n minute(s)", "", m) : qsTr("%n hour(s)", "", m / 60) })).concat([{ value: 0, text: qsTr("Never") }])
    readonly property var presses: [{ value: "menu", text: qsTr("Ask me") }, { value: "off", text: qsTr("Shut down") }, { value: "sleep", text: qsTr("Sleep") }, { value: "nothing", text: qsTr("Do nothing") }]
    readonly property var lids: [{ value: "sleep", text: qsTr("Sleep") }, { value: "lock", text: qsTr("Lock and turn off the screen") }, { value: "nothing", text: qsTr("Do nothing") }]
    Component.onCompleted: Power.loadModes()
    SetGroup {
        visible: Power.hasBattery
        Item {
            width: parent.width
            height: 84
            Rectangle {
                id: cell
                x: 20
                anchors.verticalCenter: parent.verticalCenter
                width: 92
                height: 42
                radius: 11
                color: "transparent"
                border { width: 2; color: Theme.textDim }
                Rectangle { x: 5; y: 5; height: parent.height - 10; width: Math.max(8, (parent.width - 10) * Power.level / 100); radius: 7; color: Power.charging ? Theme.good : Power.level <= 15 ? Theme.danger : Theme.accent }
                Rectangle { x: parent.width + 3; width: 5; height: 14; radius: 2; anchors.verticalCenter: parent.verticalCenter; color: Theme.textDim }
            }
            Column {
                anchors { left: cell.right; leftMargin: 28; verticalCenter: parent.verticalCenter }
                spacing: 2
                Txt { text: qsTr("%1 %").arg(Power.level); px: Theme.fontSize + 9; strong: true }
                Txt {
                    dim: true
                    text: Power.full ? qsTr("Fully charged") : Power.minutes <= 0 ? (Power.charging ? qsTr("Charging") : qsTr("On battery"))
                        : (Power.charging ? qsTr("Full in %1") : qsTr("%1 left")).arg(Power.minutes >= 60 ? qsTr("%1 h %2 min").arg(Math.floor(Power.minutes / 60)).arg(Power.minutes % 60) : qsTr("%n minute(s)", "", Power.minutes))
                }
            }
        }
    }
    SetGroup {
        visible: Power.modes.length > 1
        Line {
            icon: "ui:gauge"
            title: qsTr("Power mode")
            note: qsTr("Speed against battery life, heat and noise")
            Segments {
                anchors.verticalCenter: parent.verticalCenter
                value: Power.mode
                options: [{ value: "power-saver", text: qsTr("Save power"), icon: "ui:leaf" }, { value: "balanced", text: qsTr("Balanced") }, { value: "performance", text: qsTr("Fast"), icon: "ui:bolt" }].filter(o => Power.modes.includes(o.value))
                onChosen: v => Power.mode = v
            }
        }
    }
    SetGroup {
        title: Power.hasBattery ? qsTr("While plugged in") : qsTr("When the computer is not used")
        SetChoice { pref: "power.plugged.screen"; def: 10; icon: "ui:monitor"; title: qsTr("Turn off the screen after"); options: root.minutes }
        SetChoice { pref: "power.plugged.sleep"; def: 0; icon: "ui:sleep"; title: qsTr("Sleep after"); note: Session.canSuspend ? "" : qsTr("This computer cannot sleep"); options: root.minutes }
    }
    SetGroup {
        visible: Power.hasBattery
        title: qsTr("On battery")
        SetChoice { pref: "power.battery.screen"; def: 5; icon: "ui:monitor"; title: qsTr("Turn off the screen after"); options: root.minutes }
        SetChoice { pref: "power.battery.sleep"; def: 15; icon: "ui:sleep"; title: qsTr("Sleep after"); options: root.minutes }
        SetSwitch { pref: "power.battery.saver"; def: true; icon: "ui:leaf"; title: qsTr("Save power below 20 %"); note: qsTr("Uses the power-saving mode and dims the screen a little") }
    }
    SetGroup {
        title: qsTr("Buttons")
        SetChoice { pref: "power.button"; def: "menu"; icon: "ui:power"; title: qsTr("When I press the power button"); options: root.presses }
        SetChoice { visible: SysInfo.laptop; height: visible ? implicitHeight : 0; pref: "power.plugged.lid"; def: "sleep"; room: 260; icon: "ui:laptop"; title: qsTr("When I close the lid, plugged in"); note: qsTr("With another display connected, only the built-in one turns off"); options: root.lids }
        SetChoice { visible: SysInfo.laptop; height: visible ? implicitHeight : 0; pref: "power.battery.lid"; def: "sleep"; room: 260; icon: "ui:laptop"; title: qsTr("When I close the lid, on battery"); options: root.lids }
        SetSwitch { pref: "power.lock"; def: true; icon: "ui:lock"; title: qsTr("Ask for the password after a break"); note: qsTr("When the screen was off or the computer slept") }
    }
}
