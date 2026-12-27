import QtQuick
import MaxOS

// Any color: a field of tones, a strip of hues and the code
Column {
    id: root
    property color color: "#7aa2ff"
    property real hue: 0
    property real sat: 1
    property real val: 1
    signal changed(color color)
    spacing: 12
    function take(c) {
        hue = Math.max(0, c.hsvHue)
        sat = c.hsvSaturation
        val = c.hsvValue
        code.text = String(c).slice(-6).toUpperCase()
    }
    function send() {
        const c = Qt.hsva(hue, sat, val, 1)
        code.text = String(c).slice(-6).toUpperCase()
        root.changed(c)
    }
    Rectangle {
        id: field
        width: parent.width
        height: 150
        radius: Theme.radiusM
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "#ffffff" }
            GradientStop { position: 1; color: Qt.hsva(root.hue, 1, 1, 1) }
        }
        Rectangle { anchors.fill: parent; radius: parent.radius; gradient: Gradient { GradientStop { position: 0; color: "transparent" } GradientStop { position: 1; color: "#000000" } } }
        Rectangle { x: root.sat * field.width - 8; y: (1 - root.val) * field.height - 8; width: 16; height: 16; radius: 8; color: Qt.hsva(root.hue, root.sat, root.val, 1); border { width: 2; color: "#ffffff" } Rectangle { anchors { fill: parent; margins: -1 } radius: 9; color: "transparent"; border { width: 1; color: "#80000000" } } }
        MouseArea {
            anchors.fill: parent
            preventStealing: true
            function put(mouse) { root.sat = Math.max(0, Math.min(1, mouse.x / width)); root.val = 1 - Math.max(0, Math.min(1, mouse.y / height)); root.send() }
            onPressed: mouse => put(mouse)
            onPositionChanged: mouse => put(mouse)
        }
    }
    Rectangle {
        id: strip
        width: parent.width
        height: 16
        radius: 8
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0.000; color: "#ff0000" }
            GradientStop { position: 0.167; color: "#ffff00" }
            GradientStop { position: 0.333; color: "#00ff00" }
            GradientStop { position: 0.500; color: "#00ffff" }
            GradientStop { position: 0.667; color: "#0000ff" }
            GradientStop { position: 0.833; color: "#ff00ff" }
            GradientStop { position: 1.000; color: "#ff0000" }
        }
        Rectangle { x: root.hue * (strip.width - 20); y: -2; width: 20; height: 20; radius: 10; color: Qt.hsva(root.hue, 1, 1, 1); border { width: 2; color: "#ffffff" } }
        MouseArea {
            anchors { fill: parent; margins: -5 }
            preventStealing: true
            function put(mouse) { root.hue = Math.max(0, Math.min(0.9999, (mouse.x - 5) / strip.width)); root.send() }
            onPressed: mouse => put(mouse)
            onPositionChanged: mouse => put(mouse)
        }
    }
    Row {
        spacing: 9
        Txt { text: "#"; dim: true; anchors.verticalCenter: parent.verticalCenter }
        Field { id: code; width: 120; onEdited: t => { if (/^[0-9a-fA-F]{6}$/.test(t)) { const c = Qt.color("#" + t); root.hue = Math.max(0, c.hsvHue); root.sat = c.hsvSaturation; root.val = c.hsvValue; root.changed(c) } } }
    }
}
