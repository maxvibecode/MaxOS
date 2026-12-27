import QtQuick
import MaxOS

// A glass panel that belongs to the taskbar
Panel {
    id: root
    required property string name
    property string align: "center"
    property int panelWidth: 380
    property int panelHeight: 500
    readonly property int gap: 10
    readonly property bool upright: Theme.barPosition === "left" || Theme.barPosition === "right"
    readonly property bool openNow: Ctl.open === name
    default property alias content: holder.data
    property alias holder: holder
    signal opening()

    shown: openNow
    onShownChanged: if (shown) opening()
    display: Ctl.screen
    layer: Panel.Overlay
    reserve: -1
    keyboard: Panel.OnClick
    scope: "maxos-" + name
    appear: Theme.barPosition === "top" ? Panel.SlideDown : Theme.barPosition === "left" ? Panel.SlideRight : Theme.barPosition === "right" ? Panel.SlideLeft : Panel.SlideUp
    width: panelWidth
    height: Math.min(panelHeight, display.size.height - (upright ? 0 : Ctl.bar) - gap * 2)
    edges: {
        const side = { bottom: Panel.BottomEdge, top: Panel.TopEdge, left: Panel.LeftEdge, right: Panel.RightEdge }[Theme.barPosition]
        if (align === "center")
            return side
        if (upright)
            return side | (align === "start" ? Panel.TopEdge : Panel.BottomEdge)
        return side | (align === "start" ? Panel.LeftEdge : Panel.RightEdge)
    }
    readonly property int away: Ctl.bar + gap
    marginBottom: Theme.barPosition === "bottom" ? away : gap
    marginTop: Theme.barPosition === "top" ? away : gap
    marginLeft: Theme.barPosition === "left" ? away : gap
    marginRight: Theme.barPosition === "right" ? away : gap

    Glass {
        anchors.fill: parent
        radius: Theme.radius + 2
        shadow: Theme.shadow
        strength: Theme.blur
        Sheet { anchors.fill: parent; radius: parent.radius }
        FocusScope {
            id: holder
            anchors.fill: parent
            focus: true
            Keys.onEscapePressed: Ctl.close()
        }
    }
}
