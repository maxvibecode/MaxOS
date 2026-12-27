import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Date and time")
    readonly property date now: clock.now
    property var zones: []
    Clock { id: clock; seconds: root.visible }
    Component.onCompleted: zones = Region.timezones()
    SetGroup {
        Item {
            width: parent.width
            height: 104
            Icon { id: mark; x: 24; anchors.verticalCenter: parent.verticalCenter; name: "ui:clock"; size: 42; color: Theme.accent }
            Column {
                anchors { left: mark.right; leftMargin: 24; verticalCenter: parent.verticalCenter }
                Txt { text: Qt.formatTime(root.now, Theme.clock24 ? "HH:mm:ss" : "h:mm:ss AP"); px: Theme.fontSize + 19; strong: true }
                Txt { text: root.now.toLocaleDateString(Qt.locale(), Locale.LongFormat); dim: true }
            }
        }
    }
    SetGroup {
        SetSwitch { icon: "ui:globe"; title: qsTr("Set the time from the internet"); on: Region.ntp; onToggled: v => Region.setNtp(v) }
        Line { visible: !Region.ntp; height: visible ? implicitHeight : 0; icon: "ui:edit"; title: qsTr("Set it by hand"); Field { id: day; width: 120; text: Qt.formatDate(new Date(), "yyyy-MM-dd") } Field { id: hour; width: 80; text: Qt.formatTime(new Date(), "HH:mm") } Btn { text: qsTr("Set"); onClicked: { const d = new Date(day.text + "T" + hour.text); if (!isNaN(d)) Region.setTime(d) } } }
        SetChoice { icon: "ui:map-pin"; title: qsTr("Time zone"); note: Region.timezone; room: 300; value: Region.timezone; options: root.zones; onChosen: v => Region.setTimezone(v) }
    }
    SetGroup {
        title: qsTr("How it is shown")
        SetSegments { look: "taskbar.clock24"; def: Theme.clock24; icon: "ui:clock"; title: qsTr("Time"); options: [{ value: true, text: "15:30" }, { value: false, text: "3:30 PM" }] }
        SetSwitch { look: "taskbar.seconds"; icon: "ui:history"; title: qsTr("Show seconds in the taskbar") }
        SetChoice { pref: "calendar.firstDay"; def: -1; icon: "ui:calendar"; title: qsTr("The week starts on"); options: [{ value: -1, text: qsTr("As usual in your region") }, { value: 1, text: qsTr("Monday") }, { value: 0, text: qsTr("Sunday") }, { value: 6, text: qsTr("Saturday") }] }
        SetLink { page: "language"; icon: "ui:language"; title: qsTr("Dates and numbers"); note: Region.example(Region.formats) }
    }
    Connections { target: Region; function onFailed(message) { bad.text = message; bad.open() } }
    Ask { id: bad; title: qsTr("The clock was not changed"); cancel: "" }
}
