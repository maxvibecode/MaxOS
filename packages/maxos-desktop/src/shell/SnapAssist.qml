import QtQuick
import MaxOS

// After snapping a window: offer another one for the free half
Panel {
    id: root
    property rect free: Qt.rect(0.5, 0, 0.5, 1)
    property bool wanted: false
    property var beside: [] // these have their place already
    readonly property var windows: Windows.list.filter(w => !w.active && !w.minimized && !beside.includes(w) && (w.workspace < 0 || w.workspace === Workspaces.current)).slice(0, 9)
    shown: wanted
    layer: Panel.Overlay
    scope: "maxos-assist"
    reserve: -1
    keyboard: Panel.AllKeys
    property int picked: 0
    function choose(window) {
        place.start()
        window.focus()
        wanted = false // this removes the tiles, so it comes last
    }
    appear: Panel.Fade
    edges: Panel.TopEdge | Panel.LeftEdge
    readonly property int top: Theme.barPosition === "top" ? Ctl.bar : 0
    readonly property int left: Theme.barPosition === "left" ? Ctl.bar : 0
    readonly property int roomW: display.size.width - (Theme.barPosition === "left" || Theme.barPosition === "right" ? Ctl.bar : 0)
    readonly property int roomH: display.size.height - (Theme.barPosition === "top" || Theme.barPosition === "bottom" ? Ctl.bar : 0)
    marginLeft: left + free.x * roomW + 10
    marginTop: top + free.y * roomH + 10
    width: Math.max(200, free.width * roomW - 20)
    height: Math.max(150, free.height * roomH - 20)
    function offer(output, free) {
        for (const s of Screens.list)
            if (s.name === output)
                display = s
        root.free = free
        beside = Windows.beside()
        picked = 0
        Qt.callLater(() => root.wanted = root.windows.length > 0)
    }
    Connections {
        target: ShellLink
        function onOutsidePressed() { root.wanted = false }
    }
    Connections {
        target: Ctl
        function onOpenChanged() { if (Ctl.open !== "") root.wanted = false }
    }
    Glass {
        anchors.fill: parent
        radius: Theme.radius
        strength: Theme.blur
        Sheet { anchors.fill: parent; radius: parent.radius }
        MouseArea { anchors.fill: parent; onClicked: root.wanted = false }
        Item {
            focus: true
            Keys.onLeftPressed: root.picked = Math.max(0, root.picked - 1)
            Keys.onRightPressed: root.picked = Math.min(root.windows.length - 1, root.picked + 1)
            Keys.onUpPressed: root.picked = Math.max(0, root.picked - stage.columns)
            Keys.onDownPressed: root.picked = Math.min(root.windows.length - 1, root.picked + stage.columns)
            Keys.onTabPressed: root.picked = (root.picked + 1) % Math.max(1, root.windows.length)
            Keys.onReturnPressed: root.choose(root.windows[root.picked])
            // Any other key: the person goes on with the window. Shift, Ctrl, Alt and Super alone don't count.
            Keys.onPressed: event => { if (event.key < Qt.Key_Shift || event.key > Qt.Key_Super_R) root.wanted = false }
        }
        Item {
            id: stage
            anchors { fill: parent; margins: 20 }
            readonly property int count: root.windows.length
            readonly property int columns: count <= 1 ? 1 : count <= 4 || width < 700 ? 2 : 3
            readonly property int rows: Math.max(1, Math.ceil(count / columns))
            readonly property real cellW: Math.min(width / columns, (height / rows - 30) * 1.6, 460)
            readonly property real cellH: cellW / 1.6 + 30
            Repeater {
                model: root.wanted ? root.windows : []
                WindowTile {
                    required property var modelData
                    required property int index
                    readonly property int row: Math.floor(index / stage.columns)
                    readonly property int inRow: row === stage.rows - 1 ? stage.count - row * stage.columns : stage.columns
                    window: modelData
                    lit: index === root.picked
                    width: stage.cellW - 12
                    height: stage.cellH - 12
                    x: (stage.width - inRow * stage.cellW) / 2 + (index % stage.columns) * stage.cellW + 6
                    y: (stage.height - stage.rows * stage.cellH) / 2 + row * stage.cellH + 6
                    onPicked: root.choose(modelData)
                }
            }
            Timer { id: place; interval: 90; onTriggered: ShellLink.snapActive(root.free.x, root.free.y, root.free.width, root.free.height) }
        }
    }
}
