import QtQuick
import MaxOS

// A slider. "live" is what the person is dragging to; "moved" fires on every change.
Item {
    id: root
    property real from: 0
    property real to: 100
    property real value: 0
    property real step: 1
    property bool showValue: false
    property string label
    property var format: v => Math.round(v)
    property real live: value
    property bool held: area.pressed
    signal moved(real value)
    signal released(real value)
    implicitHeight: 28
    implicitWidth: 180
    activeFocusOnTab: true
    onValueChanged: if (!area.pressed) live = value
    Accessible.role: Accessible.Slider
    Accessible.name: label
    function put(v) {
        v = Math.round((v - from) / step) * step + from
        v = Math.max(from, Math.min(to, v))
        if (Math.abs(v - live) > step / 1000) {
            live = v
            moved(v)
        }
    }
    Keys.onLeftPressed: { put(live - Math.max(step, (to - from) / 50)); released(live) }
    Keys.onRightPressed: { put(live + Math.max(step, (to - from) / 50)); released(live) }
    readonly property real part: (live - from) / Math.max(to - from, 0.0001)
    Rectangle {
        id: groove
        anchors.verticalCenter: parent.verticalCenter
        width: parent.width - (root.showValue ? 48 : 0)
        height: 6
        radius: 3
        color: Theme.cardHover
        Rectangle {
            width: Math.max(height, knob.x + knob.width / 2)
            height: parent.height
            radius: 3
            color: root.enabled ? Theme.accent : Theme.textFaint
        }
        Rectangle {
            id: knob
            width: 18
            height: 18
            radius: 9
            x: root.part * (groove.width - width)
            anchors.verticalCenter: parent.verticalCenter
            color: Theme.dark ? "#f4f6fd" : "#ffffff"
            border { width: 1; color: Qt.rgba(0, 0, 0, 0.18) }
            Rectangle {
                anchors.centerIn: parent
                width: area.pressed ? 8 : area.containsMouse ? 11 : 9
                height: width
                radius: width / 2
                color: Theme.accent
                Behavior on width { NumberAnimation { duration: Theme.ms(100) } }
            }
        }
    }
    Rectangle {
        anchors { fill: groove; margins: -8 }
        visible: root.activeFocus && KeyWatch.keyboard
        color: "transparent"
        radius: 10
        border { width: 2; color: Theme.accent }
    }
    Txt {
        visible: root.showValue
        anchors { right: parent.right; verticalCenter: parent.verticalCenter }
        dim: true
        text: root.format(root.live)
    }
    MouseArea {
        id: area
        anchors { fill: groove; topMargin: -11; bottomMargin: -11 }
        hoverEnabled: true
        preventStealing: true
        function at(x) { root.put(root.from + (x - knob.width / 2) / (groove.width - knob.width) * (root.to - root.from)) }
        onPressed: mouse => at(mouse.x)
        onPositionChanged: mouse => { if (pressed) at(mouse.x) }
        onReleased: root.released(root.live)
        onWheel: wheel => {
            root.put(root.live + (wheel.angleDelta.y > 0 ? 1 : -1) * Math.max(root.step, (root.to - root.from) / 50))
            root.released(root.live)
        }
    }
}
