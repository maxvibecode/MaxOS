import QtQuick
import MaxOS

Line {
    id: root
    property string look
    property string pref
    property real def: 0
    property real from: 0
    property real to: 100
    property real step: 1
    property real factor: 1 // stored value times this is what people see
    property real value: Number(Setup.read(look, pref, def)) * factor
    property var format: v => Math.round(v)
    property string low
    property string high
    signal moved(real value)
    Txt { visible: root.low !== ""; width: Math.max(52, implicitWidth); horizontalAlignment: Text.AlignRight; text: root.low; dim: true; px: Theme.fontSize - (root.low === "A" ? 2 : 1); anchors.verticalCenter: parent.verticalCenter }
    Bar {
        id: bar
        anchors.verticalCenter: parent.verticalCenter
        width: 250
        label: root.title
        from: root.from
        to: root.to
        step: root.step
        value: root.value
        showValue: root.high === ""
        format: root.format
        onMoved: v => { wait.next = v; if (!wait.running) wait.start() }
        onReleased: v => { wait.stop(); wait.next = v; wait.send() }
    }
    Txt { visible: root.high !== ""; width: Math.max(52, implicitWidth); text: root.high; dim: true; px: Theme.fontSize + (root.high === "A" ? 6 : -1); anchors.verticalCenter: parent.verticalCenter }
    Timer {
        id: wait
        interval: 70
        property real next
        function send() { Setup.write(root.look, root.pref, Math.round(next / root.factor * 1000) / 1000); root.moved(next) }
        onTriggered: send()
    }
}
