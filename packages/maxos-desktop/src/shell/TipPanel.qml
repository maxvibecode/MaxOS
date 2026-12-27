import QtQuick
import MaxOS

Panel {
    id: root
    property string text
    property point at: Qt.point(0, 0)
    property int above: 0
    shown: KeyWatch.tipOwner !== null && text !== "" && Ctl.menu === null && !Peek.owner
    layer: Panel.Overlay
    scope: "maxos-tip"
    reserve: -1
    appear: Panel.Fade
    edges: Panel.TopEdge | Panel.LeftEdge
    width: label.implicitWidth + 24
    height: label.implicitHeight + 14
    marginLeft: Math.max(6, Math.min(at.x - width / 2, display.size.width - width - 6))
    marginTop: {
        const below = at.y + above + 8
        return at.y - height - 10 >= 6 ? at.y - height - 10 : below
    }
    Connections {
        target: KeyWatch
        function onTipRequested(owner, text) {
            const bar = owner.Window.window
            if (!bar || !bar.onDisplay)
                return
            root.display = bar.display
            root.text = text
            root.above = owner.height
            const p = bar.onDisplay(owner, owner.width / 2, 0)
            root.at = p
            if (Theme.barPosition === "left" || Theme.barPosition === "right")
                root.at = Qt.point(p.x + (Theme.barPosition === "left" ? 1 : -1) * (owner.width / 2 + root.width / 2 + 14), p.y + owner.height / 2 + root.height / 2 + 10)
        }
    }
    Glass {
        anchors.fill: parent
        radius: Theme.radiusM
        shadow: Theme.shadow * 0.4
        strength: Theme.blur
        Sheet { anchors.fill: parent; radius: parent.radius; dense: true }
        Txt { id: label; anchors.centerIn: parent; text: root.text; px: Theme.fontSize - 1; lineHeight: 1.15 }
    }
}
