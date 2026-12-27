import QtQuick
import MaxOS

// All open windows and the virtual desktops
Panel {
    id: root
    readonly property bool openNow: Ctl.open === "tasks"
    property int desk: Workspaces.current
    property int picked: -1
    property int target: -1   // the desktop a dragged window is over
    readonly property var windows: Windows.list.filter(w => w.workspace < 0 || w.workspace === desk)
    shown: openNow
    display: Ctl.screen
    onShownChanged: if (shown) { desk = Workspaces.current; picked = windows.length > 1 ? 1 : 0; keys.forceActiveFocus() }
    layer: Panel.Overlay
    scope: "maxos-tasks"
    reserve: -1
    keyboard: Panel.AllKeys
    appear: Panel.Fade
    edges: Panel.TopEdge | Panel.BottomEdge | Panel.LeftEdge | Panel.RightEdge
    width: display.size.width
    height: display.size.height

    Glass {
        anchors.fill: parent
        strength: Theme.blur
        Rectangle { anchors.fill: parent; color: Theme.alpha(Theme.solid, Theme.effects ? 0.55 : 0.97) }
        MouseArea { anchors.fill: parent; onClicked: Ctl.close() }
        Item {
            id: keys
            focus: true
            Keys.onEscapePressed: Ctl.close()
            Keys.onReturnPressed: root.go(root.windows[root.picked])
            Keys.onLeftPressed: root.picked = Math.max(0, root.picked - 1)
            Keys.onRightPressed: root.picked = Math.min(root.windows.length - 1, root.picked + 1)
            Keys.onUpPressed: root.picked = Math.max(0, root.picked - stage.columns)
            Keys.onDownPressed: root.picked = Math.min(root.windows.length - 1, root.picked + stage.columns)
            Keys.onTabPressed: root.picked = (root.picked + 1) % Math.max(1, root.windows.length)
            Keys.onDeletePressed: root.windows[root.picked]?.closeWindow()
        }

        // Windows, as large as they fit
        Item {
            id: stage
            anchors { left: parent.left; right: parent.right; top: parent.top; bottom: desks.top; margins: 48; bottomMargin: 24 }
            readonly property int count: root.windows.length
            readonly property int columns: {
                let best = 1, size = 0
                for (let c = 1; c <= Math.max(1, count); c++) {
                    const rows = Math.ceil(count / c)
                    const w = Math.min(width / c, (height / rows - 30) * 1.6)
                    if (w > size) { size = w; best = c }
                }
                return best
            }
            readonly property int rows: Math.max(1, Math.ceil(count / columns))
            readonly property real cellW: Math.min(560, width / columns, (height / rows - 30) * 1.6)
            readonly property real cellH: cellW / 1.6 + 30
            Txt { anchors.centerIn: parent; visible: stage.count === 0; text: qsTr("No open windows on this desktop"); dim: true; px: Theme.fontSize + 4 }
            Repeater {
                model: root.openNow ? root.windows : []
                WindowTile {
                    id: tile
                    required property var modelData
                    required property int index
                    readonly property int row: Math.floor(index / stage.columns)
                    readonly property int inRow: row === stage.rows - 1 ? stage.count - row * stage.columns : stage.columns
                    window: modelData
                    big: true
                    focusable: false
                    width: stage.cellW - 14
                    height: stage.cellH - 14
                    x: (stage.width - inRow * stage.cellW) / 2 + (index % stage.columns) * stage.cellW + 7
                    y: (stage.height - stage.rows * stage.cellH) / 2 + row * stage.cellH + 7
                    onPicked: root.go(modelData)
                    onHoveredChanged: if (hovered) root.picked = index
                    Rectangle { anchors.fill: parent; radius: Theme.radiusM + 1; color: "transparent"; border { width: 2; color: Theme.accent } visible: root.picked === tile.index }
                    // Drag a window onto a desktop below
                    movable: true
                    z: moving ? 5 : 0
                    scale: moving ? 0.4 : 1
                    opacity: moving ? 0.85 : 1
                    onMoved: (px, py) => {
                        const p = mapToItem(stage, px, py)
                        x = p.x - width / 2
                        y = p.y - height / 2
                        root.target = root.desktopAt(tile, px, py)
                    }
                    onDropped: (px, py) => {
                        const target = root.desktopAt(tile, px, py)
                        root.target = -1
                        x = Qt.binding(() => (stage.width - inRow * stage.cellW) / 2 + (index % stage.columns) * stage.cellW + 7)
                        y = Qt.binding(() => (stage.height - stage.rows * stage.cellH) / 2 + row * stage.cellH + 7)
                        if (target >= 0)
                            modelData.moveTo(target)
                    }
                }
            }
        }

        // Desktops
        Rectangle {
            id: desks
            anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: (Theme.barPosition === "bottom" ? Ctl.bar : 0) + 18 }
            width: row1.width + 24
            height: 124
            radius: Theme.radius + 4
            color: Theme.alpha(Theme.solid, 0.45)
            border { width: 1; color: Theme.line }
            Row {
                id: row1
                anchors.centerIn: parent
                spacing: 8
                Repeater {
                    model: Workspaces.names
                    Tap {
                        id: desk
                        required property int index
                        required property string modelData
                        readonly property int desktop: index
                        readonly property var mine: Windows.list.filter(w => w.workspace === index)
                        width: 148
                        height: 104
                        label: modelData
                        focusable: false
                        onClicked: { Workspaces.activate(index); Ctl.close() }
                        onHoveredChanged: hovered ? look.restart() : look.stop()
                        Timer { id: look; interval: 350; onTriggered: if (root.target < 0) root.desk = desk.index }
                        Rectangle {
                            anchors.fill: parent
                            radius: Theme.radiusM + 2
                            color: root.desk === desk.index ? Theme.cardHover : desk.hovered ? Theme.card : "transparent"
                            border { width: Workspaces.current === desk.index || root.target === desk.index ? 2 : 1; color: Workspaces.current === desk.index || root.target === desk.index ? Theme.accent : Theme.line }
                        }
                        Flow {
                            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
                            spacing: 6
                            Repeater {
                                model: desk.mine.slice(0, 8)
                                Icon { required property var modelData; size: 25; name: modelData.icon; fallback: "org.maxos.App" }
                            }
                        }
                        Txt { anchors { bottom: parent.bottom; bottomMargin: 9; horizontalCenter: parent.horizontalCenter } text: desk.modelData; px: Theme.fontSize - 1 }
                        Btn {
                            visible: desk.hovered && Workspaces.names.length > 1
                            anchors { right: parent.right; top: parent.top; margins: 4 }
                            kind: "subtle"
                            icon: "ui:close"
                            px: 10
                            implicitHeight: 22
                            focusable: false
                            onClicked: Desks.remove(desk.index)
                        }
                    }
                }
                Tap {
                    id: plus
                    readonly property int desktop: -1
                    width: 60
                    height: 104
                    label: qsTr("New desktop")
                    onClicked: Desks.add()
                    Rectangle { anchors.fill: parent; radius: Theme.radiusM + 2; color: plus.hovered ? Theme.cardHover : "transparent"; border { width: 1; color: Theme.line } }
                    Icon { anchors.centerIn: parent; name: "ui:plus"; size: 22; color: Theme.textDim }
                }
            }
        }
    }
    function desktopAt(item, x, y) {
        const p = item.mapToItem(row1, x, y)
        const found = row1.childAt(p.x, p.y)
        return found && found.desktop !== undefined ? found.desktop : -1
    }
    function go(window) {
        if (!window)
            return
        Ctl.close()
        if (window.workspace >= 0 && window.workspace !== Workspaces.current)
            Workspaces.activate(window.workspace)
        window.focus()
    }
}
