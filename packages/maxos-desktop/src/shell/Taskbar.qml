import QtQuick
import MaxOS

Panel {
    id: root
    readonly property bool upright: Theme.barPosition === "left" || Theme.barPosition === "right"
    // Touches the edge while a window fills the display
    readonly property bool filled: {
        for (const w of Windows.list)
            if (w.maximized && !w.minimized && w.displays.includes(display.name))
                return true
        return false
    }
    readonly property bool floating: Theme.barFloating && !filled
    readonly property int gap: floating ? 8 : 0
    readonly property int thick: Theme.barSize
    readonly property int glyph: Math.round(Theme.barSize * 0.50)

    shown: true
    scope: "maxos-taskbar"
    layer: Panel.Top
    appear: Panel.Plain
    edges: {
        const all = Panel.TopEdge | Panel.BottomEdge | Panel.LeftEdge | Panel.RightEdge
        return all & ~({ bottom: Panel.TopEdge, top: Panel.BottomEdge, left: Panel.RightEdge, right: Panel.LeftEdge }[Theme.barPosition])
    }
    width: upright ? thick + 8 : display.size.width
    height: upright ? display.size.height : thick + 8
    reserve: Theme.barAutoHide ? 0 : thick + (Theme.barFloating ? 8 : 0)

    // Hiding: the bar slides out of the display and leaves two pixels at the edge that bring it back
    readonly property bool wanted: !Theme.barAutoHide || pointed || (Ctl.screen === display && (Ctl.open !== "" || Ctl.menu !== null))
        || (Peek.owner !== null && Peek.bar === root) || Windows.list.some(w => w.attention)
    property real hiding: 0
    readonly property real aside: hiding * (thick + 8)
    onWantedChanged: wanted ? (leave.stop(), hiding = 0) : leave.restart()
    Component.onCompleted: if (!wanted) leave.restart()
    Timer { id: leave; interval: 600; onTriggered: root.hiding = 1 }
    Behavior on hiding { NumberAnimation { duration: Theme.ms(200); easing.type: Easing.OutCubic } }
    touchable: hiding === 0 ? Qt.rect(0, 0, 0, 0)
        : upright ? Qt.rect(Theme.barPosition === "left" ? 0 : width - 2, 0, 2, height)
        : Qt.rect(0, Theme.barPosition === "top" ? 0 : height - 2, width, 2)
    // A finger that was on the bar is now somewhere else
    Connections { target: ShellLink; enabled: Theme.barAutoHide; function onOutsidePressed() { root.pointed = false } }

    function activate(number) { tasks.itemAtIndex(number - 1)?.use() }
    function showTools() { startButton.rightClicked() }

    Glass {
        id: glass
        visible: root.hiding < 1
        x: Theme.barPosition === "right" ? 8 - root.gap + root.aside : Theme.barPosition === "left" ? root.gap - root.aside : root.gap
        y: Theme.barPosition === "bottom" ? 8 - root.gap + root.aside : Theme.barPosition === "top" ? root.gap - root.aside : root.gap
        width: root.upright ? root.thick : parent.width - root.gap * 2
        height: root.upright ? parent.height - root.gap * 2 : root.thick
        radius: root.floating ? Theme.radius + 2 : 0
        shadow: root.floating ? Theme.shadow * 0.6 : 0
        strength: Theme.blur
        Behavior on x { enabled: !Theme.barAutoHide; NumberAnimation { duration: Theme.ms(160); easing.type: Easing.OutCubic } }
        Behavior on y { enabled: !Theme.barAutoHide; NumberAnimation { duration: Theme.ms(160); easing.type: Easing.OutCubic } }
        Sheet {
            anchors { fill: parent; margins: root.floating ? 0 : -1 }
            radius: parent.radius
        }
    }
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: mouse => {
            if (mouse.button === Qt.LeftButton) {
                Ctl.close()
                return
            }
            Ctl.showMenu([
                { text: qsTr("Task Manager"), icon: "ui:activity", action: () => Apps.launch("org.maxos.TaskManager") },
                { text: qsTr("Show desktop"), icon: "ui:desktop", action: () => Windows.toggleDesktop() },
                { separator: true },
                { text: qsTr("Taskbar settings"), icon: "ui:settings", action: () => Ctl.settings("taskbar") },
            ], root.onDisplay(this, mouse.x, root.upright ? mouse.y : 0), root.display, Theme.barPosition === "bottom")
        }
        onWheel: wheel => Workspaces.activate(Workspaces.current + (wheel.angleDelta.y > 0 ? -1 : 1))
    }

    // Virtual desktops, small and quiet
    Grid {
        id: pager
        visible: Workspaces.names.length > 1 && (Prefs.revision, Prefs.get("taskbar.pager", true))
        columns: root.upright ? 1 : 99
        spacing: 2
        x: root.upright ? glass.x + (glass.width - width) / 2 : glass.x + 14
        y: root.upright ? glass.y + 14 : glass.y + (glass.height - height) / 2
        Repeater {
            model: Workspaces.names
            Tap {
                id: dot
                required property int index
                required property string modelData
                readonly property bool on: Workspaces.current === index
                width: root.upright ? 20 : (on ? 24 : 14)
                height: root.upright ? (on ? 24 : 14) : 24
                focusable: false
                tip: modelData
                label: modelData
                onClicked: Workspaces.activate(index)
                Behavior on width { NumberAnimation { duration: Theme.ms(160); easing.type: Easing.OutCubic } }
                Rectangle {
                    anchors.centerIn: parent
                    width: root.upright ? 6 : (dot.on ? 18 : 6)
                    height: root.upright ? (dot.on ? 18 : 6) : 6
                    radius: 3
                    color: dot.on ? Theme.accent : dot.hovered ? Theme.textDim : Theme.textFaint
                    Behavior on width { NumberAnimation { duration: Theme.ms(160); easing.type: Easing.OutCubic } }
                }
            }
        }
    }

    // Start, task view and programs
    Item {
        id: middle
        readonly property int room: (root.upright ? glass.height : glass.width) - Math.max(pager.width, 0) - tray.length - 60
        readonly property int wanted: heads.length + tasks.length
        readonly property int length: Math.min(wanted, room)
        readonly property int whole: root.upright ? glass.height : glass.width
        readonly property int offset: {
            if (Theme.barAlign === "start")
                return pager.visible ? (root.upright ? pager.height : pager.width) + 26 : 6
            const half = (whole - length) / 2
            return Math.max((pager.visible ? pager.width + 26 : 6), Math.min(half, whole - tray.length - length - 10))
        }
        x: root.upright ? glass.x : glass.x + offset
        y: root.upright ? glass.y + offset : glass.y
        width: root.upright ? glass.width : length
        height: root.upright ? length : glass.height
        Behavior on x { NumberAnimation { duration: Theme.ms(200); easing.type: Easing.OutCubic } }

        Grid {
            id: heads
            readonly property int length: root.upright ? height : width
            columns: root.upright ? 1 : 9
            BarButton {
                id: startButton
                bar: root
                icon: "maxos"
                label: qsTr("Start")
                tip: Ctl.open === "" ? qsTr("Start") : ""
                lit: Ctl.open === "start"
                onClicked: Ctl.toggle("start", root.display)
                onRightClicked: Ctl.showMenu([
                    { text: qsTr("Settings"), icon: "ui:settings", action: () => Ctl.settings() },
                    { text: qsTr("Files"), icon: "ui:folder", action: () => Apps.launch("org.maxos.Files") },
                    { text: qsTr("Terminal"), icon: "ui:terminal", action: () => Apps.launch("org.maxos.Terminal") },
                    { text: qsTr("Task Manager"), icon: "ui:activity", action: () => Apps.launch("org.maxos.TaskManager") },
                    { separator: true },
                    { text: qsTr("Displays"), icon: "ui:monitor", action: () => Ctl.settings("display") },
                    { text: qsTr("Network"), icon: "ui:globe", action: () => Ctl.settings("network") },
                    { text: qsTr("Installed apps"), icon: "ui:apps", action: () => Ctl.settings("apps") },
                    { text: qsTr("About this computer"), icon: "ui:info", action: () => Ctl.settings("about") },
                    { separator: true },
                    { text: qsTr("Run…"), icon: "ui:chevron-right", action: () => Ctl.show("run", root.display) },
                    { text: qsTr("Shut down or sign out"), icon: "ui:power", children: [
                        { text: qsTr("Sign out"), icon: "ui:logout", action: () => Session.logOut() },
                        { text: qsTr("Sleep"), icon: "ui:sleep", enabled: Session.canSuspend, action: () => Session.suspend() },
                        { text: Updates.ready ? qsTr("Update and restart") : qsTr("Restart"), icon: "ui:restart", action: () => Session.restart() },
                        { text: qsTr("Shut down"), icon: "ui:power", action: () => Session.shutDown() } ] },
                ], root.onDisplay(this, 0, 0), root.display, Theme.barPosition === "bottom")
            }
            BarButton {
                bar: root
                visible: (Prefs.revision, Prefs.get("taskbar.taskview", true))
                symbol: "ui:windows"
                label: qsTr("Task view")
                tip: qsTr("Task view")
                lit: Ctl.open === "tasks"
                onClicked: Ctl.toggle("tasks", root.display)
            }
        }
        ListView {
            id: tasks
            readonly property int length: count * (Theme.barLabels && !root.upright ? 160 : root.thick - 4)
            x: root.upright ? 0 : heads.width
            y: root.upright ? heads.height : 0
            width: root.upright ? parent.width : Math.min(length, parent.width - heads.width)
            height: root.upright ? Math.min(length, parent.height - heads.height) : parent.height
            orientation: root.upright ? ListView.Vertical : ListView.Horizontal
            interactive: length > (root.upright ? height : width)
            boundsBehavior: Flickable.StopAtBounds
            clip: interactive
            model: Tasks {
                id: taskModel
                display: (Prefs.revision, Prefs.get("taskbar.allDisplays", true)) ? "" : root.display.name
            }
            delegate: TaskButton { bar: root; tasks: taskModel }
            displaced: Transition { NumberAnimation { properties: "x,y"; duration: Theme.ms(180); easing.type: Easing.OutCubic } }
            move: Transition { NumberAnimation { properties: "x,y"; duration: Theme.ms(180); easing.type: Easing.OutCubic } }
            add: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.ms(180) } }
        }
    }

    TrayArea {
        id: tray
        bar: root
        plate: glass
    }
}
