import QtQuick
import MaxOS

Rectangle {
    id: root
    property real part: 0 // 0 to 1; negative while the end is not known
    property color ink: Theme.accent
    implicitHeight: 6
    implicitWidth: 200
    radius: height / 2
    color: Theme.cardHover
    clip: true
    Rectangle {
        id: bar
        height: parent.height
        radius: parent.radius
        color: root.ink
        width: root.part < 0 ? parent.width * 0.3 : Math.max(root.part > 0 ? height : 0, parent.width * Math.min(1, root.part))
        Behavior on width { enabled: root.part >= 0; NumberAnimation { duration: Theme.ms(200) } }
        SequentialAnimation on x {
            running: root.part < 0 && root.visible
            onRunningChanged: if (!running) bar.x = 0
            loops: Animation.Infinite
            NumberAnimation { from: -root.width * 0.3; to: root.width; duration: 1300; easing.type: Easing.InOutQuad }
        }
    }
}
