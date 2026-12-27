import QtQuick
import MaxOS

// The frozen display with a part to choose
Panel {
    id: root
    required property var shooter
    shown: true
    layer: Panel.Overlay
    scope: "maxos-screenshot"
    reserve: -1
    keyboard: Panel.AllKeys
    appear: Panel.Plain
    edges: Panel.TopEdge | Panel.BottomEdge | Panel.LeftEdge | Panel.RightEdge
    width: display.size.width
    height: display.size.height
    property rect part: Qt.rect(0, 0, 0, 0)
    property bool dragging: false
    readonly property string mode: shooter.mode
    function take() {
        const p = part
        if (p.width < 3 || p.height < 3)
            return
        if (shooter.film)
            shooter.record(display, p.x, p.y, p.width, p.height)
        else
            shooter.finish(Shooter.save(display.name, p))
    }
    function windowAt(x, y) {
        const w = Shooter.windows.find(w => w.display === root.display.name && x >= w.x && y >= w.y && x < w.x + w.width && y < w.y + w.height)
        if (!w)
            return Qt.rect(0, 0, 0, 0)
        const left = Math.max(0, w.x), top = Math.max(0, w.y)
        return Qt.rect(left, top, Math.min(root.width, w.x + w.width) - left, Math.min(root.height, w.y + w.height) - top)
    }
    ShotPicture { anchors.fill: parent; display: root.display.name }
    // Everything around the chosen part is darker
    component Shade: Rectangle { color: "#8c05070d" }
    Shade { width: parent.width; height: root.part.y }
    Shade { y: root.part.y; width: root.part.x; height: root.part.height }
    Shade { x: root.part.x + root.part.width; y: root.part.y; width: parent.width - x; height: root.part.height }
    Shade { y: root.part.y + root.part.height; width: parent.width; height: parent.height - y }
    Rectangle { visible: root.part.width > 0; x: root.part.x - 1; y: root.part.y - 1; width: root.part.width + 2; height: root.part.height + 2; color: "transparent"; border { width: 2; color: Theme.accent } }
    Rectangle {
        visible: root.part.width > 0
        x: Math.max(6, Math.min(root.part.x, root.width - width - 6))
        y: root.part.y > 34 ? root.part.y - 32 : root.part.y + 8
        width: size.implicitWidth + 18
        height: 25
        radius: Theme.radiusS
        color: "#d911141d"
        Txt { id: size; anchors.centerIn: parent; text: Math.round(root.part.width) + " × " + Math.round(root.part.height); color: "#ffffff"; px: 12; font.features: { "tnum": 1 } }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        focus: true
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        cursorShape: root.mode === "area" ? Qt.CrossCursor : Qt.PointingHandCursor
        property point from
        Keys.onEscapePressed: root.shooter.finish("")
        Keys.onReturnPressed: root.take()
        onPressed: mouse => {
            if (mouse.button === Qt.RightButton) { root.shooter.finish(""); return }
            if (root.mode === "area") { from = Qt.point(mouse.x, mouse.y); root.dragging = true; root.part = Qt.rect(mouse.x, mouse.y, 0, 0) }
        }
        onPositionChanged: mouse => {
            if (root.mode === "window")
                root.part = root.windowAt(mouse.x, mouse.y)
            else if (root.mode === "screen")
                root.part = Qt.rect(0, 0, root.width, root.height)
            else if (root.dragging) {
                const x = Math.max(0, Math.min(root.width, mouse.x)), y = Math.max(0, Math.min(root.height, mouse.y))
                root.part = Qt.rect(Math.min(x, from.x), Math.min(y, from.y), Math.abs(x - from.x), Math.abs(y - from.y))
            }
        }
        onReleased: mouse => {
            if (mouse.button === Qt.RightButton)
                return
            root.dragging = false
            if (root.mode === "screen")
                root.part = Qt.rect(0, 0, root.width, root.height)
            root.take()
        }
        onExited: if (root.mode !== "area") root.part = Qt.rect(0, 0, 0, 0)
    }
    onModeChanged: part = Qt.rect(0, 0, 0, 0)
    // Tools
    Rectangle {
        visible: !root.dragging
        anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 22 }
        width: tools.implicitWidth + 20
        height: 56
        radius: Theme.radius + 4
        color: "#f0161923"
        border { width: 1; color: "#30ffffff" }
        MouseArea { anchors.fill: parent }
        component Tool: Tap {
            id: tool
            property string icon
            property string text
            property bool on: false
            width: row.implicitWidth + 24
            height: 38
            label: text || tip
            focusable: false
            Rectangle { anchors.fill: parent; radius: Theme.radiusM; color: tool.on ? Theme.accent : tool.hovered ? "#24ffffff" : "transparent" }
            Row {
                id: row
                anchors.centerIn: parent
                spacing: 8
                Icon { name: tool.icon; size: 18; color: tool.on ? Theme.onAccent : "#ffffff"; anchors.verticalCenter: parent.verticalCenter }
                Txt { visible: tool.text !== ""; text: tool.text; color: tool.on ? Theme.onAccent : "#ffffff"; font.weight: Font.Medium; anchors.verticalCenter: parent.verticalCenter }
            }
        }
        component Rule: Rectangle { width: 1; height: 26; color: "#30ffffff"; anchors.verticalCenter: parent.verticalCenter }
        Row {
            id: tools
            anchors.centerIn: parent
            spacing: 5
            Tool { icon: "ui:camera"; tip: qsTr("Picture"); on: !root.shooter.film; onClicked: root.shooter.film = false }
            Tool { icon: "ui:video"; tip: qsTr("Video"); on: root.shooter.film; onClicked: root.shooter.film = true }
            Rule {}
            Tool { icon: "ui:cut"; text: qsTr("Area"); on: root.mode === "area"; onClicked: root.shooter.mode = "area" }
            Tool { icon: "ui:window"; text: qsTr("Window"); on: root.mode === "window"; onClicked: root.shooter.mode = "window" }
            Tool { icon: "ui:monitor"; text: qsTr("Whole screen"); on: root.mode === "screen"; onClicked: root.shooter.mode = "screen" }
            Rule {}
            Tool { visible: root.shooter.film; icon: root.shooter.sound ? "ui:volume-3" : "ui:volume-0"; tip: root.shooter.sound ? qsTr("With sound") : qsTr("Without sound"); onClicked: root.shooter.sound = !root.shooter.sound }
            Tool { visible: !root.shooter.film; icon: "ui:clock"; tip: qsTr("In 3 seconds, time to open a menu"); onClicked: root.shooter.start("area", 3) }
            Tool { icon: "ui:close"; tip: qsTr("Close"); onClicked: root.shooter.finish("") }
        }
    }
}
