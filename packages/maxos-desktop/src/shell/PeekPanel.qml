import QtQuick
import MaxOS

// Pictures of a program's windows above its taskbar button
Panel {
    id: root
    readonly property var windows: Peek.windows.filter(w => w)
    readonly property int each: 208
    readonly property bool upright: Theme.barPosition === "left" || Theme.barPosition === "right"
    shown: Peek.owner !== null && windows.length > 0 && Ctl.open === "" && Ctl.menu === null
    display: Peek.bar ? Peek.bar.display : Screens.first
    layer: Panel.Overlay
    scope: "maxos-peek"
    reserve: -1
    appear: Theme.barPosition === "top" ? Panel.SlideDown : Theme.barPosition === "bottom" ? Panel.SlideUp : Panel.Fade
    edges: Panel.TopEdge | Panel.LeftEdge
    readonly property int perRow: Math.max(1, Math.floor((display.size.width - 40) / (each + 6)))
    width: Math.min(windows.length, perRow) * (each + 6) + 14
    height: Math.ceil(windows.length / perRow) * 166 + 14
    readonly property point at: Peek.owner && Peek.bar ? Peek.bar.onDisplay(Peek.owner, Peek.owner.width / 2, 0) : Qt.point(0, 0)
    marginLeft: Math.max(8, Math.min(upright ? (Theme.barPosition === "left" ? at.x + Theme.barSize / 2 + 18 : at.x - width - Theme.barSize / 2 - 18) : at.x - width / 2, display.size.width - width - 8))
    marginTop: Theme.barPosition === "bottom" ? display.size.height - Ctl.bar - height - 10 : Theme.barPosition === "top" ? Ctl.bar + 10 : Math.min(at.y, display.size.height - height - 8)
    Glass {
        anchors.fill: parent
        radius: Theme.radius + 2
        shadow: Theme.shadow
        strength: Theme.blur
        Sheet { anchors.fill: parent; radius: parent.radius }
        HoverHandler { onHoveredChanged: Peek.held = hovered }
        Grid {
            x: 10
            y: 10
            columns: root.perRow
            spacing: 6
            Repeater {
                model: root.shown ? root.windows : []
                WindowTile {
                    required property var modelData
                    window: modelData
                    width: root.each
                    height: 160
                    onPicked: { modelData.focus(); Peek.close() }
                }
            }
        }
    }
}
