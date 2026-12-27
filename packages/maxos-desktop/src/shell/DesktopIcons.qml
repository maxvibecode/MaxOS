import QtQuick
import MaxOS

// The icons, on the first display. Their window lies above the wallpaper and is only as large
// as they need. While an icon or the selection frame moves, it covers the whole display.
Panel {
    id: root
    property var paper: null // the wallpaper of this display
    readonly property bool bright: !!paper && paper.bright
    // Room without the taskbar
    readonly property int bar: Theme.barAutoHide ? 0 : Theme.barSize + (Theme.barFloating ? 8 : 0)
    readonly property int room: display.size.width - 20 - (Theme.barPosition === "left" || Theme.barPosition === "right" ? bar : 0)
    readonly property int roomH: display.size.height - 20 - (Theme.barPosition === "top" || Theme.barPosition === "bottom" ? bar : 0)
    display: Screens.first
    shown: files.count > 0 && !!paper && paper.drawn
    layer: Panel.Bottom
    scope: "maxos-desktop"
    reserve: -1
    appear: Panel.Plain
    // Only a new name needs the keyboard at once
    keyboard: area.renaming >= 0 ? Panel.AllKeys : Panel.OnClick
    edges: Panel.TopEdge | Panel.LeftEdge
    marginLeft: 10 + (Theme.barPosition === "left" ? bar : 0)
    marginTop: 10 + (Theme.barPosition === "top" ? bar : 0)
    // The last row has room for the long name of a chosen icon
    width: wide ? room : Math.max(1, Math.min(room, fit.width * area.cellW))
    height: wide ? roomH : Math.max(1, Math.min(roomH, fit.height * area.cellH + 40))

    readonly property bool wide: dragging || band.visible || landing
    property bool dragging: false
    property bool landing: false
    property size fit: files.used
    Timer { id: settled; interval: 260; onTriggered: { root.landing = false; root.fit = files.used } }

    readonly property bool ready: !!paper && paper.drawn && (!shown || drawn)
    onReadyChanged: if (ready) files.ready()

    // What happens on an empty place, from the wallpaper and from the gaps between the icons.
    // X and Y count from the corner of DISPLAY.
    readonly property Item keys: area
    function press(x, y) {
        area.forceActiveFocus()
        area.renaming = -1
        area.chosen = []
        Ctl.close()
        area.from = Qt.point(x - marginLeft, y - marginTop)
        band.visible = false
    }
    function move(x, y) {
        const a = area.from, bx = x - marginLeft, by = y - marginTop
        band.x = Math.min(a.x, bx)
        band.y = Math.min(a.y, by)
        band.width = Math.abs(bx - a.x)
        band.height = Math.abs(by - a.y)
        band.visible = band.width + band.height > 8
        const rows = []
        for (let i = 0; i < icons.count; i++) {
            const o = icons.itemAt(i)
            if (o.x + 16 < band.x + band.width && o.x + o.width - 16 > band.x && o.y + 6 < band.y + band.height && o.y + o.height - 14 > band.y)
                rows.push(i)
        }
        area.chosen = rows
    }
    function release(x, y, button, where) {
        band.visible = false
        if (button === Qt.RightButton)
            area.menu(x, y, where)
    }
    function drop(paths, move) { files.bring(paths, move) }
    function local(urls) { return urls.map(u => decodeURIComponent(u.toString().replace(/^file:\/\//, ""))) }

    Item {
        id: area
        width: root.room
        height: root.roomH
        property point from
        readonly property int size: (Prefs.revision, Prefs.get("desktop.iconSize", 48))
        readonly property int cellW: size + 52
        readonly property int cellH: size + 56
        property var chosen: []
        property int renaming: -1
        property int target: -1 // the folder or trash below the icon that is being moved
        function under(x, y, except) {
            for (let i = 0; i < icons.count; i++) {
                const o = icons.itemAt(i)
                if (i !== except && !chosen.includes(i) && (o.model.dir && !o.model.special || o.model.path === "trash:///")
                    && x > o.x + 14 && x < o.x + o.width - 14 && y > o.y + 6 && y < o.y + o.height - 14)
                    return i
            }
            return -1
        }
        function choose(row, add) {
            if (add)
                chosen = chosen.includes(row) ? chosen.filter(r => r !== row) : [...chosen, row]
            else if (!chosen.includes(row))
                chosen = [row]
        }
        focus: true
        Keys.onPressed: event => {
            const one = chosen.length ? chosen[chosen.length - 1] : -1
            if (event.key === Qt.Key_Delete)
                files.trash(files.paths(chosen))
            else if (event.key === Qt.Key_F2 && one >= 0)
                renaming = one
            else if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && one >= 0)
                chosen.forEach(r => files.open(r))
            else if (event.matches(StandardKey.Copy))
                Clipboard.putFiles(files.paths(chosen), false)
            else if (event.matches(StandardKey.Cut))
                Clipboard.putFiles(files.paths(chosen), true)
            else if (event.matches(StandardKey.Paste))
                paste()
            else if (event.matches(StandardKey.SelectAll))
                chosen = Array.from({ length: files.count }, (_, i) => i)
            else if (event.key === Qt.Key_Escape)
                chosen = []
            else if ([Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down].includes(event.key))
                step(event.key)
            else
                return
            event.accepted = true
        }
        function paste() { files.bring(Clipboard.files(), Clipboard.filesMove()) }
        function step(key) {
            const from = icons.itemAt(chosen.length ? chosen[chosen.length - 1] : 0)
            if (!from)
                return
            if (!chosen.length) {
                chosen = [0]
                return
            }
            let best = -1, near = 1e9
            for (let i = 0; i < icons.count; i++) {
                const o = icons.itemAt(i), dx = o.cellX - from.cellX, dy = o.cellY - from.cellY
                const ahead = key === Qt.Key_Left ? -dx : key === Qt.Key_Right ? dx : key === Qt.Key_Up ? -dy : dy
                const aside = key === Qt.Key_Left || key === Qt.Key_Right ? Math.abs(dy) : Math.abs(dx)
                if (ahead > 0 && ahead + aside * 3 < near) {
                    near = ahead + aside * 3
                    best = i
                }
            }
            if (best >= 0)
                chosen = [best]
        }

        DesktopFiles {
            id: files
            rows: Math.floor(area.height / area.cellH)
            columns: Math.floor(area.width / area.cellW)
            onUsedChanged: {
                root.fit = Qt.size(Math.max(root.fit.width, used.width), Math.max(root.fit.height, used.height))
                settled.restart()
            }
            onCountChanged: area.chosen = []
            onFailed: reason => Notifications.tell(qsTr("That did not work"), reason, "dialog-error")
        }

        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            onPressed: mouse => root.press(mouse.x + root.marginLeft, mouse.y + root.marginTop)
            onPositionChanged: mouse => { if (pressedButtons & Qt.LeftButton) root.move(mouse.x + root.marginLeft, mouse.y + root.marginTop) }
            onReleased: mouse => root.release(mouse.x + root.marginLeft, mouse.y + root.marginTop, mouse.button, root.display)
        }
        function menu(x, y, where) {
            const size = v => ({ text: ({ 40: qsTr("Small icons"), 48: qsTr("Medium icons"), 72: qsTr("Large icons") })[v], checked: area.size === v, action: () => Prefs.set("desktop.iconSize", v) })
            const visible = Prefs.get("desktop.files", true)
            Ctl.showMenu([
                { text: qsTr("View"), icon: "ui:apps", children: [size(40), size(48), size(72), { separator: true },
                    { text: qsTr("Show desktop files"), checked: visible, action: () => Prefs.set("desktop.files", !visible) }] },
                { text: qsTr("Sort by"), icon: "ui:sort", children: [
                    { text: qsTr("Name"), action: () => files.arrange("name") },
                    { text: qsTr("Type"), action: () => files.arrange("type") },
                    { text: qsTr("Date changed"), action: () => files.arrange("time") }] },
                { separator: true },
                { text: qsTr("Paste"), icon: "ui:paste", enabled: Clipboard.files().length > 0, action: () => area.paste() },
                { text: qsTr("New"), icon: "ui:plus", children: [
                    { text: qsTr("Folder"), icon: "ui:folder-new", action: () => area.renaming = files.create("folder") },
                    { text: qsTr("Text file"), icon: "ui:document", action: () => area.renaming = files.create("text") }] },
                { text: qsTr("Open in Terminal"), icon: "ui:terminal", action: () => Apps.run(["maxos-terminal"], files.folder()) },
                { separator: true },
                { text: qsTr("Display settings"), icon: "ui:monitor", action: () => Ctl.settings("display") },
                { text: qsTr("Change the look"), icon: "ui:palette", action: () => Ctl.settings("themes") },
            ], Qt.point(x, y), where, false)
        }

        Repeater {
            id: icons
            model: files
            Item {
                id: tile // "icon" is a property of the text field
                required property int index
                required property var model
                readonly property int cellX: model.cellX
                readonly property int cellY: model.cellY
                readonly property bool on: area.chosen.includes(index)
                property bool dragging: false
                visible: cellX >= 0
                width: area.cellW
                height: area.cellH
                x: cellX * area.cellW
                y: cellY * area.cellH
                z: dragging ? 3 : on ? 2 : 1
                opacity: dragging ? 0.75 : 1
                Behavior on x { enabled: !tile.dragging; NumberAnimation { duration: Theme.ms(180); easing.type: Easing.OutCubic } }
                Behavior on y { enabled: !tile.dragging; NumberAnimation { duration: Theme.ms(180); easing.type: Easing.OutCubic } }
                Accessible.role: Accessible.Button
                Accessible.name: model.name
                Rectangle {
                    anchors { fill: parent; margins: 2; bottomMargin: Math.max(2, parent.height - label.y - label.height - 4) }
                    radius: Theme.radiusM
                    visible: tile.on || mouse.containsMouse || drop.containsDrag || area.target === tile.index
                    color: tile.on ? Theme.alpha(Theme.accent, 0.30) : Qt.rgba(1, 1, 1, 0.12)
                    border { width: 1; color: tile.on ? Theme.alpha(Theme.accent, 0.65) : Qt.rgba(1, 1, 1, 0.14) }
                }
                Icon {
                    id: picture
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: 8
                    size: area.size
                    name: tile.model.picture || tile.model.icon
                    fallback: "text-x-generic"
                    radius: tile.model.picture ? Theme.radiusS : 0
                }
                Icon { visible: tile.model.link; anchors { left: picture.left; bottom: picture.bottom } size: 18; name: "emblem-symbolic-link" }
                // An edge around the text keeps it readable over any picture
                Repeater {
                    model: [[-1, 0], [1, 0], [0, -1], [0, 1], [0, 2], [1, 2], [-1, 2]]
                    Txt {
                        required property var modelData
                        x: label.x + modelData[0]
                        y: label.y + modelData[1]
                        width: label.width
                        height: label.height
                        text: label.text
                        px: label.px
                        color: root.bright ? Qt.rgba(1, 1, 1, 0.42) : Qt.rgba(0, 0, 0, 0.38)
                        horizontalAlignment: Text.AlignHCenter
                        wrapMode: Text.Wrap
                        maximumLineCount: label.maximumLineCount
                        visible: label.visible
                    }
                }
                Txt {
                    id: label
                    visible: area.renaming !== tile.index
                    x: 5
                    y: picture.y + picture.height + 5
                    width: parent.width - 10
                    text: tile.model.name
                    color: root.bright ? "#141824" : "#ffffff"
                    px: Theme.fontSize - 1
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    maximumLineCount: tile.on ? 4 : 2
                }
                Loader {
                    active: tile.index >= 0 && area.renaming === tile.index
                    x: 0
                    y: label.y - 2
                    width: parent.width
                    sourceComponent: Field {
                        implicitHeight: 28
                        px: Theme.fontSize - 1
                        color: Theme.solid
                        text: tile.model.name
                        Component.onCompleted: {
                            input.forceActiveFocus()
                            const dot = text.lastIndexOf(".")
                            input.select(0, dot > 0 && !tile.model.dir ? dot : text.length)
                        }
                        onAccepted: { if (files.rename(tile.index, text)) area.renaming = -1; area.forceActiveFocus() }
                        input.Keys.onEscapePressed: { area.renaming = -1; area.forceActiveFocus() }
                    }
                }
                MouseArea {
                    id: mouse
                    anchors { fill: parent; margins: 4 }
                    enabled: area.renaming !== tile.index
                    hoverEnabled: true
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    property point grip
                    onPressed: m => {
                        area.forceActiveFocus()
                        area.renaming = -1
                        Ctl.close()
                        area.choose(tile.index, m.modifiers & Qt.ControlModifier)
                        grip = Qt.point(m.x, m.y)
                    }
                    onPositionChanged: m => {
                        if (!(pressedButtons & Qt.LeftButton))
                            return
                        if (!tile.dragging && Math.abs(m.x - grip.x) + Math.abs(m.y - grip.y) > 8)
                            tile.dragging = root.dragging = true
                        if (tile.dragging) {
                            tile.x += m.x - grip.x
                            tile.y += m.y - grip.y
                            area.target = tile.model.special ? -1 : area.under(tile.x + tile.width / 2, tile.y + tile.height / 2, tile.index)
                        }
                    }
                    onReleased: {
                        if (!tile.dragging)
                            return
                        const cx = Math.round(tile.x / area.cellW), cy = Math.round(tile.y / area.cellH)
                        root.landing = true
                        tile.dragging = root.dragging = false
                        if (area.target >= 0)
                            files.give(files.paths(area.chosen), area.target, true)
                        else
                            files.place(tile.index, cx, cy)
                        area.target = -1
                        tile.x = Qt.binding(() => tile.cellX * area.cellW)
                        tile.y = Qt.binding(() => tile.cellY * area.cellH)
                    }
                    onDoubleClicked: m => { if (m.button === Qt.LeftButton) files.open(tile.index) }
                    onClicked: m => {
                        if (m.button !== Qt.RightButton)
                            return
                        const p = root.onDisplay(mouse, m.x, m.y)
                        const special = tile.model.special, path = tile.model.path
                        Ctl.showMenu(special ? [
                            { text: qsTr("Open"), icon: "ui:folder-open", action: () => files.open(tile.index) },
                            path === "trash:///" ? { text: qsTr("Empty trash"), icon: "ui:trash", danger: true, action: () => files.emptyTrash() } : null,
                            path === "computer:///" ? { text: qsTr("About this computer"), icon: "ui:info", action: () => Ctl.settings("about") } : null,
                            { separator: true },
                            { text: qsTr("Choose desktop icons"), icon: "ui:settings", action: () => Ctl.settings("wallpaper") },
                        ] : [
                            { text: qsTr("Open"), icon: "ui:folder-open", action: () => area.chosen.forEach(r => files.open(r)) },
                            { text: qsTr("Open with…"), icon: "ui:apps", enabled: !tile.model.dir, action: () => Apps.run(["maxos-open", "--choose", path]) },
                            { separator: true },
                            { text: qsTr("Cut"), icon: "ui:cut", action: () => Clipboard.putFiles(files.paths(area.chosen), true) },
                            { text: qsTr("Copy"), icon: "ui:copy", action: () => Clipboard.putFiles(files.paths(area.chosen), false) },
                            { text: qsTr("Rename"), icon: "ui:edit", action: () => area.renaming = tile.index },
                            { separator: true },
                            { text: qsTr("Move to trash"), icon: "ui:trash", danger: true, action: () => files.trash(files.paths(area.chosen)) },
                            { separator: true },
                            { text: qsTr("Properties"), icon: "ui:info", action: () => Apps.run(["maxos-files", "--properties", path]) },
                        ], p, root.display, false)
                    }
                }
                DropArea {
                    id: drop
                    anchors.fill: parent
                    enabled: tile.model.dir && !tile.model.special || tile.model.path === "trash:///"
                    keys: ["text/uri-list"]
                    onDropped: event => {
                        files.give(root.local(event.urls), tile.index, event.proposedAction === Qt.MoveAction)
                        event.accept()
                    }
                }
            }
        }
        Rectangle {
            id: band
            visible: false
            z: 10
            radius: 3
            color: Theme.alpha(Theme.accent, 0.18)
            border { width: 1; color: Theme.alpha(Theme.accent, 0.8) }
        }
        DropArea {
            anchors.fill: parent
            z: -1
            keys: ["text/uri-list"]
            onDropped: event => {
                files.bring(root.local(event.urls), event.proposedAction === Qt.MoveAction)
                event.accept()
            }
        }
    }
}
