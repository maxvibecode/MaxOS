import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Mouse and touchpad")
    SetGroup {
        title: qsTr("Mouse")
        SetBar { pref: "mouse.speed"; def: 0; factor: 100; from: -100; to: 100; icon: "ui:cursor"; title: qsTr("Pointer speed"); low: qsTr("Slow"); high: qsTr("Fast") }
        SetSwitch { pref: "mouse.acceleration"; def: true; icon: "ui:gauge"; title: qsTr("Speed up fast movements"); note: qsTr("Off is more exact for games") }
        SetBar { pref: "mouse.scroll"; def: 1; factor: 100; from: 25; to: 300; step: 5; icon: "ui:mouse"; title: qsTr("Scrolling"); low: qsTr("Slow"); high: qsTr("Fast") }
        SetSwitch { pref: "mouse.natural"; icon: "ui:arrow-down"; title: qsTr("Turn the wheel around"); note: qsTr("The page follows your finger, as on a phone") }
        SetSegments { pref: "mouse.leftHanded"; def: false; icon: "ui:mouse"; title: qsTr("Main button"); options: [{ value: false, text: qsTr("Left") }, { value: true, text: qsTr("Right") }] }
        SetBar { pref: "mouse.doubleClick"; def: 400; from: 200; to: 900; step: 20; icon: "ui:clock"; title: qsTr("Time for a double-click"); low: qsTr("Short"); high: qsTr("Long") }
        SetSwitch { pref: "mouse.middlePaste"; def: true; icon: "ui:paste"; title: qsTr("Paste with the middle button"); note: qsTr("Selected text is copied by itself, the wheel button inserts it") }
        Line {
            icon: "ui:check-circle"
            title: qsTr("Try it")
            note: qsTr("Double-click the box")
            Rectangle {
                id: box
                property int hits: 0
                width: 130
                height: 40
                radius: Theme.radiusM
                color: hits % 2 ? Theme.accent : Theme.cardHover
                Txt { anchors.centerIn: parent; text: box.hits ? qsTr("%n time(s)", "", box.hits) : qsTr("Double-click"); color: box.hits % 2 ? Theme.onAccent : Theme.text }
                MouseArea { anchors.fill: parent; onDoubleClicked: box.hits++ }
            }
        }
    }
    SetGroup {
        visible: SysInfo.touchpad
        title: qsTr("Touchpad")
        SetSwitch { pref: "touchpad.on"; def: true; icon: "ui:touchpad"; title: qsTr("Touchpad") }
        SetSwitch { pref: "touchpad.offWithMouse"; icon: "ui:mouse"; title: qsTr("Turn it off while a mouse is connected") }
        SetBar { pref: "touchpad.speed"; def: 0; factor: 100; from: -100; to: 100; icon: "ui:cursor"; title: qsTr("Pointer speed"); low: qsTr("Slow"); high: qsTr("Fast") }
        SetSwitch { pref: "touchpad.tap"; def: true; icon: "ui:touchpad"; title: qsTr("Tap to click"); note: qsTr("Two fingers for a right-click, three for the middle button") }
        SetSwitch { pref: "touchpad.tapDrag"; def: true; icon: "ui:snap"; title: qsTr("Tap and hold to drag") }
        SetSegments { pref: "touchpad.rightClick"; def: "clickfinger"; icon: "ui:cursor"; title: qsTr("Right-click by pressing"); options: [{ value: "clickfinger", text: qsTr("With two fingers") }, { value: "corner", text: qsTr("In the corner") }] }
        SetSwitch { pref: "touchpad.natural"; def: true; icon: "ui:arrow-down"; title: qsTr("The page follows your fingers") }
        SetSegments { pref: "touchpad.edgeScroll"; def: false; icon: "ui:menu"; title: qsTr("Scroll"); options: [{ value: false, text: qsTr("With two fingers") }, { value: true, text: qsTr("At the edge") }] }
        SetBar { pref: "touchpad.scroll"; def: 1; factor: 100; from: 25; to: 300; step: 5; icon: "ui:mouse"; title: qsTr("Scrolling speed"); low: qsTr("Slow"); high: qsTr("Fast") }
        SetSwitch { pref: "touchpad.gestures"; def: true; icon: "ui:windows"; title: qsTr("Swipe with three or four fingers"); note: qsTr("Up for all windows, down for the desktop. Sideways, three fingers go to the next window and four to the next desktop.") }
        SetSwitch { pref: "touchpad.offWhileTyping"; def: true; icon: "ui:keyboard"; title: qsTr("Ignore it while typing") }
    }
    SetGroup {
        SetLink { page: "fonts"; icon: "ui:cursor"; title: qsTr("Pointer theme and size") }
    }
}
