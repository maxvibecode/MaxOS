import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Windows and desktops")
    SetGroup {
        title: qsTr("Snapping")
        SetSwitch { id: snap; pref: "windows.snap"; def: true; icon: "ui:snap"; title: qsTr("Snap windows"); note: qsTr("Drag a window to an edge, or press Win and an arrow key") }
        SetSwitch { pref: "windows.snapMenu"; def: true; usable: snap.on; icon: "ui:layout"; title: qsTr("Show layouts at the maximize button"); note: qsTr("Rest the pointer on the button to choose a place for the window") }
        SetSwitch { pref: "windows.snapAssist"; def: true; usable: snap.on; icon: "ui:windows"; title: qsTr("Suggest a window for the other side") }
    }
    SetGroup {
        title: qsTr("Desktops")
        note: qsTr("Win + Tab shows them all. Win + Ctrl + arrow keys switches between them.")
        Repeater {
            model: Desks.names
            Line {
                id: desk
                required property string modelData
                required property int index
                icon: "ui:desktop"
                title: qsTr("Desktop %1").arg(index + 1)
                implicitHeight: 52
                Field { width: 220; text: desk.modelData; anchors.verticalCenter: parent.verticalCenter; onAccepted: Desks.rename(desk.index, text); input.onEditingFinished: if (text !== desk.modelData) Desks.rename(desk.index, text) }
                Btn { kind: "subtle"; icon: "ui:trash"; tip: qsTr("Remove"); enabled: Desks.names.length > 1; onClicked: Desks.remove(desk.index) }
            }
        }
        Line { icon: "ui:plus"; title: qsTr("Another desktop"); Btn { text: qsTr("Add"); enabled: Desks.names.length < 12; onClicked: Desks.add() } }
    }
    SetGroup {
        title: qsTr("Title bars")
        SetSegments { look: "titlebar.buttons"; def: "right"; icon: "ui:window"; title: qsTr("Buttons"); options: [{ value: "left", text: qsTr("Left") }, { value: "right", text: qsTr("Right") }] }
        SetSegments { look: "titlebar.align"; def: "left"; icon: "ui:text"; title: qsTr("Title"); options: [{ value: "left", text: qsTr("Left") }, { value: "center", text: qsTr("Center") }] }
        SetBar { look: "titlebar.height"; def: 34; from: 26; to: 48; icon: "ui:sliders"; title: qsTr("Height"); low: qsTr("Slim"); high: qsTr("Tall") }
    }
    SetGroup {
        title: qsTr("Behavior")
        SetChoice { pref: "windows.placement"; def: "cascade"; icon: "ui:map-pin"; title: qsTr("New windows open"); options: [{ value: "cascade", text: qsTr("One below the other") }, { value: "center", text: qsTr("In the middle") }, { value: "automatic", text: qsTr("Where there is space") }, { value: "cursor", text: qsTr("At the pointer") }] }
        SetSwitch { pref: "windows.focusFollowsMouse"; icon: "ui:cursor"; title: qsTr("Use the window below the pointer"); note: qsTr("Type into a window without clicking it first") }
        SetSwitch { pref: "windows.raiseOnFocus"; icon: "ui:arrow-up"; title: qsTr("Bring that window to the front as well") }
    }
}
