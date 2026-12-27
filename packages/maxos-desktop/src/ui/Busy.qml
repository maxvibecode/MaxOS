import QtQuick
import MaxOS

// Three dots that swell in turn, cheap to draw without a graphics card
Item {
    id: root
    property int size: 20
    property color color: Theme.accent
    implicitWidth: size * 1.3
    implicitHeight: size
    property int step: 0
    Timer {
        running: root.visible
        interval: 160
        repeat: true
        onTriggered: root.step = (root.step + 1) % 4
    }
    Row {
        anchors.centerIn: parent
        spacing: root.size * 0.16
        Repeater {
            model: 3
            Rectangle {
                required property int index
                width: root.size * 0.26
                height: width
                radius: width / 2
                anchors.verticalCenter: parent.verticalCenter
                color: root.color
                opacity: root.step === index ? 1 : 0.35
                scale: root.step === index ? 1.25 : 1
                Behavior on opacity { NumberAnimation { duration: Theme.ms(150) } }
                Behavior on scale { NumberAnimation { duration: Theme.ms(150) } }
            }
        }
    }
}
