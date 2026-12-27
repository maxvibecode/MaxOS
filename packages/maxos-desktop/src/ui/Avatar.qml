import QtQuick
import MaxOS

Item {
    id: root
    property int size: 32
    property string picture: Session.picture
    property string name: Session.fullName
    implicitWidth: size
    implicitHeight: size
    Icon { anchors.fill: parent; visible: root.picture !== ""; name: root.picture; size: root.size; radius: root.size / 2 }
    Icon {
        anchors.fill: parent
        visible: root.picture === ""
        name: "disc:" + Theme.accent + "," + Theme.accent2
        size: root.size
        Txt { anchors.centerIn: parent; text: root.name.slice(0, 1).toUpperCase(); px: root.size * 0.44; strong: true; color: Theme.onAccent }
    }
}
