import QtQuick
import MaxOS

BarButton {
    id: root
    required property int index
    required property var tasks
    required property string app
    required property string name
    required property bool pinned
    required property var windows
    required property bool active
    required property int open
    required property var model
    icon: model.icon
    label: name
    lit: active || calling
    glow: calling ? Qt.alpha(Theme.warn, 0.24) : "transparent"
    // One of its windows wants to be noticed
    readonly property bool calling: windows.some(w => w?.attention ?? false)
    onCallingChanged: calling ? call.restart() : call.stop()
    readonly property bool wide: Theme.barLabels && !bar.upright
    width: wide ? 160 : bar.upright ? bar.thick : bar.thick - 4
    height: bar.upright ? bar.thick - 4 : bar.thick

    function use() {
        if (open === 0) {
            pulse.start()
            Apps.launch(app)
        } else if (open === 1) {
            const w = windows[0]
            w.inFront ? w.minimize() : w.focus()
        } else {
            // Step through the program's windows
            const at = windows.findIndex(w => w.inFront)
            const next = windows.find(w => w.attention) ?? windows[(at + 1) % windows.length]
            next.focus()
        }
    }
    onClicked: { Ctl.close(); use() }
    onMiddleClicked: { pulse.start(); Apps.launch(app) }
    onRightClicked: {
        const info = Apps.info(app)
        const entries = (info.actions ?? []).map(a => ({ text: a.name, icon: a.icon || "ui:chevron-right", action: () => Apps.launch(app, a.id) }))
        if (entries.length)
            entries.push({ separator: true })
        if (info.id)
            entries.push({ text: info.name, icon: info.icon, action: () => Apps.launch(app) },
                { text: pinned ? qsTr("Unpin from taskbar") : qsTr("Pin to taskbar"), icon: pinned ? "ui:unpin" : "ui:pin", action: () => tasks.pin(app, !pinned) })
        if (open > 0)
            entries.push({ separator: true }, { text: open > 1 ? qsTr("Close all windows") : qsTr("Close window"), icon: "ui:close", action: () => { for (const w of windows) w.closeWindow() } })
        Ctl.showMenu(entries, bar.onDisplay(root, 0, 0), bar.display, Theme.barPosition === "bottom")
    }
    // Tell the window manager where windows shrink to
    function tell() { for (const w of windows) w?.setButton(face) }
    onWindowsChanged: Qt.callLater(tell)
    onXChanged: Qt.callLater(tell)

    onHoveredChanged: hovered && open > 0 ? peek.restart() : (peek.stop(), Peek.leave(root))
    Timer { id: peek; interval: Peek.owner ? 60 : 420; onTriggered: if (Ctl.open === "" && !Ctl.menu) Peek.show(root, root.windows, root.bar) }
    tip: open === 0 ? name : ""

    SequentialAnimation {
        id: pulse
        NumberAnimation { target: root; property: "grow"; to: 0.78; duration: Theme.ms(110); easing.type: Easing.OutQuad }
        NumberAnimation { target: root; property: "grow"; to: 1; duration: Theme.ms(260); easing.type: Easing.OutBack }
    }
    SequentialAnimation {
        id: call
        loops: 3
        onStopped: root.grow = 1
        NumberAnimation { target: root; property: "grow"; to: 1.16; duration: Theme.ms(220); easing.type: Easing.OutQuad }
        NumberAnimation { target: root; property: "grow"; to: 1; duration: Theme.ms(380); easing.type: Easing.InOutQuad }
        PauseAnimation { duration: Theme.ms(260) }
    }
    Txt {
        visible: root.wide
        anchors { left: parent.left; leftMargin: root.glyph + 16; right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
        text: root.open === 1 ? root.windows[0]?.title ?? root.name : root.name
    }
    Binding { target: root.face.children[0]; property: "anchors.horizontalCenterOffset"; value: root.wide ? -root.width / 2 + root.glyph / 2 + 11 : 0 }
    // Marks for open windows
    Rectangle {
        visible: root.open > 0
        readonly property int span: root.active || root.calling ? 16 : root.open > 1 ? 10 : 5
        width: root.bar.upright ? 3 : span
        height: root.bar.upright ? span : 3
        radius: 1.5
        color: root.calling ? Theme.warn : root.active ? Theme.accent : Theme.textDim
        x: root.bar.upright ? (Theme.barPosition === "left" ? 1 : parent.width - 4) : (parent.width - width) / 2
        y: root.bar.upright ? (parent.height - height) / 2 : Theme.barPosition === "top" ? 1 : parent.height - 4
        Behavior on width { NumberAnimation { duration: Theme.ms(170); easing.type: Easing.OutCubic } }
        Behavior on height { NumberAnimation { duration: Theme.ms(170); easing.type: Easing.OutCubic } }
    }

    // Drag to another place
    movable: pinned
    onMoved: (x, y) => {
        const view = root.ListView.view
        const p = root.mapToItem(view.contentItem, bar.upright ? width / 2 : x, bar.upright ? y : height / 2)
        const to = view.indexAt(p.x, p.y)
        if (to >= 0 && to !== index)
            tasks.move(index, to)
    }
    opacity: moving ? 0.6 : 1
    z: moving ? 2 : 0
}
