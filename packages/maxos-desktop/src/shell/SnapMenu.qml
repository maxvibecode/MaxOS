import QtQuick
import MaxOS

// Layouts that appear under a window's maximize button
Panel {
    id: root
    property rect button
    property bool wanted: false
    property bool byKey: false // for the active window instead of the one under the pointer
    function openFor(window) {
        if (!window || wanted) {
            wanted = false
            return
        }
        for (const s of Screens.list)
            if (window.displays.includes(s.name))
                display = s
        byKey = true
        at = 0
        button = Qt.rect(display.size.width / 2, display.size.height / 4, 0, 0)
        wanted = true
    }
    // With the keyboard: every place of every layout, in reading order
    readonly property var places: [].concat(...layouts.map((l, i) => l.map((p, j) => ({ layout: i, place: j, area: p }))))
    property int at: 0
    function step(rows) { // to the layout above or below
        const now = places[at], to = places.findIndex(p => p.layout === now.layout + rows * grid.columns && p.place === 0)
        if (to >= 0)
            at = to
    }
    function pick(area) {
        wanted = false
        byKey ? ShellLink.snapActive(...area) : ShellLink.snap(...area)
    }
    shown: wanted
    keyboard: byKey ? Panel.AllKeys : Panel.NoKeys
    layer: Panel.Overlay
    scope: "maxos-snap"
    reserve: -1
    appear: Panel.Fade
    edges: Panel.TopEdge | Panel.LeftEdge
    width: grid.width + 24
    height: grid.height + 24
    marginLeft: Math.max(8, Math.min(button.x + button.width / 2 - width / 2, display.size.width - width - 8))
    marginTop: Math.min(button.y + button.height + 6, display.size.height - height - 8)
    readonly property var layouts: [
        [[0, 0, 1 / 2, 1], [1 / 2, 0, 1 / 2, 1]],
        [[0, 0, 2 / 3, 1], [2 / 3, 0, 1 / 3, 1]],
        [[0, 0, 1 / 3, 1], [1 / 3, 0, 1 / 3, 1], [2 / 3, 0, 1 / 3, 1]],
        [[0, 0, 1 / 2, 1], [1 / 2, 0, 1 / 2, 1 / 2], [1 / 2, 1 / 2, 1 / 2, 1 / 2]],
        [[0, 0, 1 / 2, 1 / 2], [1 / 2, 0, 1 / 2, 1 / 2], [0, 1 / 2, 1 / 2, 1 / 2], [1 / 2, 1 / 2, 1 / 2, 1 / 2]],
        [[0, 0, 1 / 4, 1], [1 / 4, 0, 1 / 2, 1], [3 / 4, 0, 1 / 4, 1]],
    ]
    Connections {
        target: ShellLink
        function onSnapMenu(output, rect) {
            if (!Prefs.get("windows.snapMenu", true))
                return
            for (const s of Screens.list)
                if (s.name === output)
                    root.display = s
            root.byKey = false
            root.button = rect
            gone.stop()
            root.wanted = true
        }
        function onSnapMenuCancelled() { gone.restart() }
        function onOutsidePressed() { root.wanted = false }
    }
    Timer { id: gone; interval: 260; onTriggered: if (!over.hovered) root.wanted = false }
    Glass {
        anchors.fill: parent
        radius: Theme.radius
        shadow: Theme.shadow
        strength: Theme.blur
        Sheet { anchors.fill: parent; radius: parent.radius; dense: true }
        Item {
            focus: true
            Keys.onEscapePressed: root.wanted = false
            Keys.onLeftPressed: root.at = Math.max(0, root.at - 1)
            Keys.onRightPressed: root.at = Math.min(root.places.length - 1, root.at + 1)
            Keys.onUpPressed: root.step(-1)
            Keys.onDownPressed: root.step(1)
            Keys.onReturnPressed: root.pick(root.places[root.at].area)
            Keys.onSpacePressed: root.pick(root.places[root.at].area)
        }
        HoverHandler { id: over; onHoveredChanged: if (!hovered) gone.restart(); else gone.stop() }
        Grid {
            id: grid
            anchors.centerIn: parent
            columns: 3
            spacing: 12
            Repeater {
                model: root.layouts
                Item {
                    id: layout
                    required property var modelData
                    required property int index
                    width: 104
                    height: 66
                    Repeater {
                        model: layout.modelData
                        Tap {
                            id: zone
                            required property var modelData
                            required property int index
                            readonly property bool lit: hovered || root.byKey && root.places[root.at].layout === layout.index && root.places[root.at].place === index
                            focusable: false
                            x: modelData[0] * layout.width + 1.5
                            y: modelData[1] * layout.height + 1.5
                            width: modelData[2] * layout.width - 3
                            height: modelData[3] * layout.height - 3
                            label: qsTr("Place window here")
                            onClicked: root.pick(modelData)
                            Rectangle {
                                anchors.fill: parent
                                radius: Theme.radiusS - 1
                                color: zone.lit ? Theme.accent : Theme.cardHover
                                border { width: 1; color: zone.lit ? Theme.accent : Theme.line }
                                Behavior on color { ColorAnimation { duration: Theme.ms(90) } }
                            }
                        }
                    }
                }
            }
        }
    }
}
