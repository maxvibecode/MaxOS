import QtQuick
import MaxOS

// Notifications and the calendar
Flyout {
    id: root
    name: "center"
    align: "end"
    panelWidth: 384
    panelHeight: 780
    onOpening: { calendar.reset(); Notifications.markSeen(); list.positionViewAtBeginning() }

    Item {
        anchors { left: parent.left; right: parent.right; top: parent.top; bottom: rule.top; margins: 16; bottomMargin: 0 }
        Txt { id: head; x: 4; height: 32; text: qsTr("Notifications"); strong: true; px: Theme.fontSize + 1 }
        Row {
            anchors { right: parent.right; verticalCenter: head.verticalCenter }
            spacing: 2
            Btn { kind: "subtle"; icon: Notifications.quiet ? "ui:bell-off" : "ui:bell"; checked: Notifications.quiet; tip: Notifications.quiet ? qsTr("Do not disturb is on") : qsTr("Do not disturb"); onClicked: Notifications.quiet = !Notifications.quiet }
            Btn { visible: Notifications.count > 0; kind: "subtle"; text: qsTr("Clear all"); px: Theme.fontSize - 1; onClicked: Notifications.clear() }
        }
        Column {
            anchors.centerIn: parent
            visible: Notifications.count === 0
            spacing: 10
            Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "ui:bell"; size: 34; color: Theme.textFaint }
            Txt { text: qsTr("Nothing new"); dim: true }
        }
        ListView {
            id: list
            anchors { left: parent.left; right: parent.right; top: head.bottom; topMargin: 8; bottom: parent.bottom }
            clip: true
            spacing: 8
            model: root.openNow ? Notifications : null
            boundsBehavior: Flickable.StopAtBounds
            pixelAligned: true
            delegate: NoteCard {
                required property var model
                width: list.width
                note: model
                onUsed: Ctl.close()
            }
            remove: Transition { NumberAnimation { property: "opacity"; to: 0; duration: Theme.ms(120) } }
            displaced: Transition { NumberAnimation { property: "y"; duration: Theme.ms(180); easing.type: Easing.OutCubic } }
            Wheel { view: list }
            ScrollMark { parent: list; view: list }
        }
    }
    Rectangle { id: rule; anchors { left: parent.left; right: parent.right; bottom: calendar.top; bottomMargin: 10; leftMargin: 16; rightMargin: 16 } height: 1; color: Theme.line }
    Calendar { id: calendar; anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 16 } }
}
