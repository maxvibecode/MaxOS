import QtQuick
import MaxOS

// A square button on the taskbar. Its clickable area reaches the display's edge.
Tap {
    id: root
    required property var bar
    property string icon
    property string symbol
    property bool lit: false
    property color glow: "transparent" // when it wants to be noticed
    property real grow: 1
    property int inset: 4
    property int glyph: bar.glyph
    default property alias content: face.data
    property alias face: face
    implicitWidth: bar.upright ? bar.thick : bar.thick - 4
    implicitHeight: bar.upright ? bar.thick - 4 : bar.thick
    buttons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
    area.anchors.bottomMargin: Theme.barPosition === "bottom" ? -8 : 0
    area.anchors.topMargin: Theme.barPosition === "top" ? -8 : 0
    area.anchors.leftMargin: Theme.barPosition === "left" ? -8 : 0
    area.anchors.rightMargin: Theme.barPosition === "right" ? -8 : 0
    Rectangle {
        id: face
        anchors { fill: parent; margins: root.inset; leftMargin: root.bar.upright ? root.inset : 2; rightMargin: root.bar.upright ? root.inset : 2; topMargin: root.bar.upright ? 2 : root.inset; bottomMargin: root.bar.upright ? 2 : root.inset }
        radius: Theme.radiusM
        color: root.pressed ? Theme.cardPressed : root.glow.a > 0 ? root.glow : root.lit ? Theme.cardHover : root.hovered ? Theme.cardHover : "transparent"
        border { width: root.lit || root.hovered ? 1 : 0; color: Theme.line }
        Behavior on color { ColorAnimation { duration: Theme.ms(100) } }
        Icon {
            anchors.centerIn: parent
            visible: root.icon !== "" || root.symbol !== ""
            name: root.symbol !== "" ? root.symbol : root.icon
            fallback: "org.maxos.App"
            size: Math.round((root.symbol !== "" ? root.glyph * 0.84 : root.glyph) * (root.pressed ? 0.88 : 1))
            color: Theme.text
            scale: root.grow
        }
    }
}
