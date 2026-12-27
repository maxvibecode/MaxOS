import QtQuick
import MaxOS

// Battery with its real level
Item {
    id: root
    property int size: 20
    property color color: Theme.text
    implicitWidth: size
    implicitHeight: size
    Icon { anchors.fill: parent; name: Power.charging ? "ui:battery-charging" : "ui:battery"; size: root.size; color: root.color }
    Rectangle {
        visible: !Power.charging
        x: root.size * 0.19
        y: root.size * 0.38
        width: root.size * 0.545 * Math.max(0.08, Power.level / 100)
        height: root.size * 0.24
        radius: root.size * 0.05
        color: Power.level <= 10 ? Theme.danger : Power.level <= 20 ? Theme.warn : root.color
    }
}
