import QtQuick
import MaxOS

// The end of the taskbar: icons of programs, state of the computer, clock
Item {
    id: root
    required property var bar
    required property Item plate
    readonly property bool upright: bar.upright
    readonly property int length: (upright ? grid.height : grid.width) + 8
    readonly property int most: (Prefs.revision, Prefs.get("taskbar.trayIcons", 4))
    property bool all: false
    x: upright ? plate.x : plate.x + plate.width - width - 4
    y: upright ? plate.y + plate.height - height - 4 : plate.y
    width: upright ? plate.width : grid.width
    height: upright ? grid.height : plate.height

    readonly property string networkIcon: !Network.available ? "ui:wired-off" : Network.airplane ? "ui:airplane"
        : Network.kind === "wired" ? "ui:wired" : Network.kind === "mobile" ? "ui:mobile-data"
        : Network.kind === "wifi" ? "ui:wifi-" + Math.max(1, Math.ceil(Network.strength / 25)) : Network.hasWifi ? "ui:wifi-off" : "ui:wired-off"
    readonly property string volumeIcon: !Audio.available || Audio.muted || Audio.volume === 0 ? "ui:volume-0" : "ui:volume-" + (Audio.volume > 60 ? 3 : Audio.volume > 25 ? 2 : 1)

    Connections {
        target: Tray
        function onMenuReady(key, entries, x, y) {
            const convert = list => list.map(e => e.separator ? { separator: true } : {
                text: e.label, icon: e.icon, image: e.image, enabled: e.enabled, checked: e.check !== "" ? e.checked : undefined,
                children: e.submenu || e.children.length ? convert(e.children) : undefined,
                action: () => Tray.menuClicked(key, e.id) })
            Ctl.showMenu(convert(entries), Qt.point(x, y), root.bar.display, Theme.barPosition === "bottom")
        }
    }

    Grid {
        id: grid
        columns: root.upright ? 1 : 99
        BarButton {
            bar: root.bar
            visible: Recorder.on
            width: root.upright ? root.bar.thick : 84
            height: root.upright ? 40 : root.bar.thick
            label: qsTr("Stop recording")
            tip: label
            onClicked: Recorder.stop()
            Row {
                anchors.centerIn: parent
                spacing: 8
                Rectangle { width: 11; height: 11; radius: 6; color: Theme.danger; anchors.verticalCenter: parent.verticalCenter; opacity: Recorder.seconds % 2 ? 0.45 : 1 }
                Txt { visible: !root.upright; text: Math.floor(Recorder.seconds / 60) + ":" + String(Recorder.seconds % 60).padStart(2, "0"); font.features: { "tnum": 1 }; anchors.verticalCenter: parent.verticalCenter }
            }
        }
        BarButton {
            bar: root.bar
            visible: Consent.sharing
            width: root.upright ? root.bar.thick : 58
            height: root.upright ? 58 : root.bar.thick
            label: qsTr("Stop sharing your screen")
            tip: qsTr("A program shows your screen to others. Click to stop.")
            onClicked: Consent.stopSharing()
            Grid {
                anchors.centerIn: parent
                columns: root.upright ? 1 : 2
                spacing: 7
                horizontalItemAlignment: Grid.AlignHCenter
                verticalItemAlignment: Grid.AlignVCenter
                Rectangle { width: 9; height: 9; radius: 5; color: Theme.danger }
                Icon { name: "ui:cast"; size: 19; color: Theme.text }
            }
        }
        BarButton {
            bar: root.bar
            visible: Tray.count > root.most
            symbol: root.all ? "ui:chevron-right" : "ui:chevron-left"
            glyph: root.bar.glyph * 0.7
            width: root.upright ? root.bar.thick : 26
            height: root.upright ? 26 : root.bar.thick
            tip: root.all ? qsTr("Show fewer icons") : qsTr("Show hidden icons")
            onClicked: root.all = !root.all
        }
        Repeater {
            model: Tray
            BarButton {
                id: item
                required property int index
                required property var model
                bar: root.bar
                visible: (index < root.most || root.all || model.status === "NeedsAttention")
                width: root.upright ? root.bar.thick : 32
                height: root.upright ? 32 : root.bar.thick
                tip: model.tip
                label: model.title
                area.onWheel: wheel => Tray.scroll(index, wheel.angleDelta.y || wheel.angleDelta.x, wheel.angleDelta.y === 0)
                readonly property point place: root.bar.onDisplay(item, 0, 0)
                onClicked: Tray.activate(index, place.x, place.y)
                onMiddleClicked: Tray.middle(index, place.x, place.y)
                onRightClicked: Tray.openMenu(index, place.x, place.y)
                Icon {
                    anchors.centerIn: parent
                    size: 18
                    name: item.model.icon
                    fallback: "ui:apps"
                    image: item.model.picture
                    color: Theme.text
                }
            }
        }
        BarButton {
            bar: root.bar
            visible: ShellLink.keyboardLayouts > 1
            width: root.upright ? root.bar.thick : 38
            height: root.upright ? 32 : root.bar.thick
            tip: ShellLink.keyboardLayout
            label: qsTr("Keyboard layout")
            onClicked: ShellLink.setKeyboardLayout((ShellLink.keyboardLayoutIndex + 1) % ShellLink.keyboardLayouts)
            Txt { anchors.centerIn: parent; text: Layouts.brief(ShellLink.keyboardLayout); strong: true; px: Theme.fontSize - 1 }
        }
        BarButton {
            bar: root.bar
            visible: KeyMap.touchscreen || !KeyMap.keyboard
            width: root.upright ? root.bar.thick : 34
            height: root.upright ? 32 : root.bar.thick
            symbol: "ui:keyboard"
            glyph: 19
            label: qsTr("Keyboard on the screen")
            tip: label
            lit: Ctl.typing || (Prefs.revision, Prefs.get("accessibility.keyboard", false))
            onClicked: {
                const open = lit
                Ctl.typing = false
                Prefs.set("accessibility.keyboard", !open)
            }
        }
        BarButton {
            id: cluster
            bar: root.bar
            lit: Ctl.open === "quick"
            width: root.upright ? root.bar.thick : icons.implicitWidth + 24
            height: root.upright ? icons.implicitHeight + 24 : root.bar.thick
            label: qsTr("Quick settings")
            tip: Ctl.open ? "" : [Network.name || (Network.online ? qsTr("Connected") : qsTr("No network")), Audio.muted ? qsTr("Sound off") : qsTr("Volume %1%").arg(Audio.volume), Power.hasBattery ? qsTr("Battery %1%").arg(Power.level) : ""].filter(t => t).join("\n")
            onClicked: Ctl.toggle("quick", root.bar.display)
            onRightClicked: Ctl.showMenu([
                { text: qsTr("Network settings"), icon: "ui:globe", action: () => Ctl.settings("network") },
                { text: qsTr("Sound settings"), icon: "ui:volume-3", action: () => Ctl.settings("sound") },
                Power.hasBattery ? { text: qsTr("Power settings"), icon: "ui:battery", action: () => Ctl.settings("power") } : null,
            ], root.bar.onDisplay(cluster, 0, 0), root.bar.display, Theme.barPosition === "bottom")
            area.onWheel: wheel => {
                Audio.volume = Math.max(0, Math.min(100, Audio.volume + (wheel.angleDelta.y > 0 ? 2 : -2)))
            }
            Grid {
                id: icons
                anchors.centerIn: parent
                columns: root.upright ? 1 : 9
                spacing: 9
                Icon { visible: Audio.micInUse; name: "ui:mic"; size: 18; color: Theme.accent }
                Icon { name: root.networkIcon; size: 18; color: Network.online || Network.kind === "none" ? Theme.text : Theme.warn; opacity: Network.connecting ? 0.5 : 1 }
                Icon { visible: Bluetooth.connectedName !== ""; name: "ui:bluetooth"; size: 18; color: Theme.text }
                Icon { name: root.volumeIcon; size: 18; color: Theme.text }
                BatteryMark { visible: Power.hasBattery; size: 20 }
            }
        }
        BarButton {
            id: clock
            bar: root.bar
            lit: Ctl.open === "center"
            width: root.upright ? root.bar.thick : Math.max(time.implicitWidth, date.visible ? date.implicitWidth : 0) + 24 + (badge.visible ? 24 : 0)
            height: root.upright ? 56 : root.bar.thick
            label: qsTr("Clock and notifications")
            tip: Ctl.open ? "" : now.toLocaleDateString(Qt.locale(), Locale.LongFormat)
            onClicked: Ctl.toggle("center", root.bar.display)
            onRightClicked: Ctl.showMenu([
                { text: qsTr("Do not disturb"), icon: "ui:bell-off", checked: Notifications.quiet, action: () => Notifications.quiet = !Notifications.quiet },
                { text: qsTr("Date and time settings"), icon: "ui:clock", action: () => Ctl.settings("time") },
                { text: qsTr("Notification settings"), icon: "ui:bell", action: () => Ctl.settings("notifications") },
            ], root.bar.onDisplay(clock, 0, 0), root.bar.display, Theme.barPosition === "bottom")
            readonly property date now: watch.now
            // A bar at the side is narrow, so these get a line of their own there
            readonly property string rest: (Theme.barSeconds ? ":ss" : "") + (Theme.clock24 ? "" : " AP")
            Clock { id: watch; seconds: Theme.barSeconds }
            Column {
                anchors { verticalCenter: parent.verticalCenter; horizontalCenter: parent.horizontalCenter; horizontalCenterOffset: badge.visible && !root.upright ? -11 : 0 }
                spacing: 1
                Txt {
                    id: time
                    x: root.upright ? (parent.width - width) / 2 : parent.width - width
                    // Without AM or PM in the format, the hours would count to 23
                    text: root.upright ? Qt.formatTime(clock.now, Theme.clock24 ? "HH:mm" : "h:mm AP").split(" ")[0] : Qt.formatTime(clock.now, (Theme.clock24 ? "HH:mm" : "h:mm") + clock.rest)
                    font.weight: Font.Medium
                    font.features: { "tnum": 1 }
                    px: Theme.fontSize - (root.upright ? 1 : 0)
                }
                Txt {
                    visible: root.upright && clock.rest !== ""
                    x: (parent.width - width) / 2
                    text: Qt.formatTime(clock.now, clock.rest).trim()
                    dim: true
                    font.features: { "tnum": 1 }
                    px: Theme.fontSize - 2
                }
                Txt {
                    id: date
                    visible: root.bar.thick >= 42
                    x: root.upright ? (parent.width - width) / 2 : parent.width - width
                    // Without the year where there is little room
                    text: root.upright ? Qt.formatDate(clock.now, Qt.locale().dateFormat(Locale.ShortFormat).replace(/[^dM.]*y+[^dM]*/, "")) : clock.now.toLocaleDateString(Qt.locale(), Locale.ShortFormat)
                    dim: true
                    px: Theme.fontSize - 2
                }
            }
            Rectangle {
                id: badge
                visible: Notifications.unseen > 0 || Notifications.quiet
                anchors { right: parent.right; rightMargin: root.upright ? 2 : 8; verticalCenter: parent.verticalCenter; verticalCenterOffset: root.upright ? -20 : 0 }
                width: Math.max(16, count.implicitWidth + 9)
                height: 16
                radius: 8
                color: Notifications.quiet ? "transparent" : Theme.accent
                Txt { id: count; anchors.centerIn: parent; visible: !Notifications.quiet; text: Math.min(99, Notifications.unseen); px: 10; strong: true; color: Theme.onAccent }
                Icon { anchors.centerIn: parent; visible: Notifications.quiet; name: "ui:bell-off"; size: 15; color: Theme.textDim }
            }
        }
        Tap {
            // Show desktop: the very end of the bar
            focusable: false
            width: root.upright ? root.bar.thick : 10
            height: root.upright ? 10 : root.bar.thick
            tip: qsTr("Show desktop")
            label: tip
            area.anchors.rightMargin: root.upright ? 0 : -12
            onClicked: Windows.toggleDesktop()
            Rectangle {
                anchors.centerIn: parent
                width: root.upright ? 18 : 2
                height: root.upright ? 2 : 18
                radius: 1
                color: parent.hovered ? Theme.text : Theme.line
            }
        }
    }
}
