import QtQuick
import MaxOS

// A month to look at or to pick a day from
Item {
    id: root
    property date today: new Date()
    property date chosen: today
    property int year: today.getFullYear()
    property int month: today.getMonth()
    property bool pickMonth: false
    implicitHeight: 330
    function reset() { today = new Date(); chosen = today; year = today.getFullYear(); month = today.getMonth(); pickMonth = false }
    function step(by) {
        if (pickMonth) {
            year += by
            return
        }
        const d = new Date(year, month + by, 1)
        year = d.getFullYear()
        month = d.getMonth()
    }
    readonly property int startDay: {
        const own = (Prefs.revision, Prefs.get("calendar.firstDay", -1))
        return own < 0 ? Qt.locale().firstDayOfWeek : own
    }
    readonly property var days: {
        const first = new Date(year, month, 1)
        const lead = (first.getDay() - startDay + 7) % 7
        return Array.from({ length: 42 }, (_, i) => new Date(year, month, 1 - lead + i))
    }
    Txt { id: big; x: 4; text: Region.day(root.today); strong: true; px: Theme.fontSize + 1 }
    Tap {
        id: name
        anchors { left: parent.left; top: big.bottom; topMargin: 10 }
        width: title.implicitWidth + 40
        height: 30
        label: title.text
        onClicked: root.pickMonth = !root.pickMonth
        Rectangle { anchors.fill: parent; radius: Theme.radiusM; color: name.hovered ? Theme.cardHover : "transparent" }
        Txt { id: title; x: 6; anchors.verticalCenter: parent.verticalCenter; font.weight: Font.Medium; text: root.pickMonth ? root.year : new Date(root.year, root.month, 1).toLocaleDateString(Qt.locale(), "MMMM yyyy") }
        Icon { anchors { left: title.right; leftMargin: 6; verticalCenter: parent.verticalCenter } name: root.pickMonth ? "ui:chevron-up" : "ui:chevron-down"; size: 14; color: Theme.textDim }
    }
    Row {
        anchors { right: parent.right; verticalCenter: name.verticalCenter }
        Btn { kind: "subtle"; icon: "ui:chevron-up"; implicitHeight: 30; onClicked: root.step(-1) }
        Btn { kind: "subtle"; icon: "ui:chevron-down"; implicitHeight: 30; onClicked: root.step(1) }
    }
    WheelHandler { onWheel: event => root.step(event.angleDelta.y > 0 ? -1 : 1) }
    Grid {
        visible: !root.pickMonth
        anchors { left: parent.left; right: parent.right; top: name.bottom; topMargin: 6 }
        columns: 7
        readonly property int cell: Math.floor(width / 7)
        Repeater {
            model: 7
            Txt {
                required property int index
                width: parent.cell
                height: 28
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                dim: true
                px: Theme.fontSize - 2
                text: Qt.locale().dayName((index + root.startDay) % 7, Locale.ShortFormat).slice(0, 2)
            }
        }
        Repeater {
            model: root.days
            Tap {
                id: day
                required property date modelData
                readonly property bool now: modelData.toDateString() === root.today.toDateString()
                readonly property bool on: modelData.toDateString() === root.chosen.toDateString()
                readonly property bool inside: modelData.getMonth() === root.month
                width: parent.cell
                height: 36
                focusable: false
                label: modelData.toLocaleDateString(Qt.locale(), Locale.LongFormat)
                onClicked: root.chosen = modelData
                Rectangle {
                    anchors.centerIn: parent
                    width: 32
                    height: 32
                    radius: Math.min(16, Theme.radiusM + 4)
                    color: day.now ? Theme.accent : day.hovered ? Theme.cardHover : "transparent"
                    border { width: day.on && !day.now ? 1 : 0; color: Theme.accent }
                }
                Txt {
                    anchors.centerIn: parent
                    text: day.modelData.getDate()
                    color: day.now ? Theme.onAccent : day.inside ? Theme.text : Theme.textFaint
                    font.weight: day.now ? Font.DemiBold : Font.Normal
                    px: Theme.fontSize - 1
                }
            }
        }
    }
    Grid {
        visible: root.pickMonth
        anchors { left: parent.left; right: parent.right; top: name.bottom; topMargin: 14 }
        columns: 4
        spacing: 6
        Repeater {
            model: 12
            Btn {
                required property int index
                width: (parent.width - 18) / 4
                implicitHeight: 56
                kind: "subtle"
                checked: index === root.month
                text: Qt.locale().monthName(index, Locale.ShortFormat)
                onClicked: { root.month = index; root.pickMonth = false }
            }
        }
    }
}
