import QtQuick
import MaxOS

// A short message for volume, brightness and keyboard layout keys, and the name of a new desktop
Panel {
    id: root
    property string kind: "volume"
    property bool up: false
    function show(what) { kind = what; up = true; timer.restart() }
    readonly property bool words: kind === "layout" || kind === "desktop"
    shown: up && Ctl.open !== "quick" && Ctl.open !== "tasks"
    display: Ctl.screen
    layer: Panel.Overlay
    scope: "maxos-osd"
    reserve: -1
    appear: Theme.barPosition === "top" ? Panel.SlideDown : Panel.SlideUp
    edges: Theme.barPosition === "top" ? Panel.TopEdge : Panel.BottomEdge
    marginBottom: (Theme.barPosition === "bottom" ? Ctl.bar : 0) + 24
    marginTop: Ctl.bar + 24
    width: words ? Math.max(180, name.implicitWidth + 80) : 260
    height: 52
    Timer { id: timer; interval: root.kind === "desktop" ? 900 : 1500; onTriggered: root.up = false }
    Connections {
        target: Workspaces
        property int last: -1
        function onChanged() {
            if (last >= 0 && Workspaces.current !== last && Ctl.open === "")
                root.show("desktop")
            last = Workspaces.current
        }
    }
    readonly property bool off: kind === "volume" ? Audio.muted : kind === "mic" ? Audio.micMuted : false
    readonly property int level: kind === "volume" ? Audio.volume : kind === "mic" ? Audio.micVolume : Power.brightness
    Glass {
        anchors.fill: parent
        radius: Math.min(26, Theme.radius + 8)
        shadow: Theme.shadow
        strength: Theme.blur
        Sheet { anchors.fill: parent; radius: parent.radius }
        Icon {
            id: icon
            anchors { left: parent.left; leftMargin: 20; verticalCenter: parent.verticalCenter }
            size: 21
            color: root.off ? Theme.textDim : Theme.accent
            name: root.kind === "desktop" ? "ui:desktop" : root.kind === "layout" ? "ui:keyboard" : root.kind === "brightness" ? "ui:sun" : root.kind === "mic" ? (root.off ? "ui:mic-off" : "ui:mic")
                : root.off || root.level === 0 ? "ui:volume-0" : "ui:volume-" + (root.level > 60 ? 3 : root.level > 25 ? 2 : 1)
        }
        Txt { id: name; visible: root.words; anchors { left: icon.right; leftMargin: 14; verticalCenter: parent.verticalCenter } text: root.kind === "desktop" ? Workspaces.names[Workspaces.current] ?? "" : ShellLink.keyboardLayout; font.weight: Font.Medium }
        Progress {
            visible: !root.words
            anchors { left: icon.right; leftMargin: 14; right: number.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
            part: root.off ? 0 : root.level / 100
        }
        Txt {
            id: number
            visible: !root.words
            anchors { right: parent.right; rightMargin: 18; verticalCenter: parent.verticalCenter }
            width: 30
            horizontalAlignment: Text.AlignRight
            text: root.level
            font.weight: Font.Medium
            font.features: { "tnum": 1 }
        }
    }
}
