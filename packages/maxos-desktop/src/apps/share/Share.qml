import QtQuick
import MaxOS

/*
 * "What should they see?" The portal starts this when a program wants to show the
 * screen to others (packages/maxos-portal):
 *   maxos-share [ID of the program]
 * The choices come in as lines, "Monitor: NAME MODEL (NAME)" and "Window: TITLE (ID)".
 * The chosen line goes back. No line means no.
 */
Panel {
    id: root
    readonly property var app: Apps.info(startArguments[0] ?? "")
    property var displays: []
    property var windows: []
    property string picked
    property bool ready: false
    readonly property int perRow: Math.max(2, Math.min(3, Math.floor((display.size.width - 100) / 240)))
    readonly property int each: 232
    function answer(line) {
        if (line !== "")
            Lines.write(line)
        Qt.quit()
    }
    function pick(line) {
        if (picked === line)
            answer(line)
        else
            picked = line
    }
    // Where the program that asks is
    display: Screens.list.find(s => s.name === Windows.active?.displays[0]) ?? Screens.first
    shown: ready
    layer: Panel.Overlay
    scope: "maxos-ask"
    reserve: -1
    keyboard: Panel.AllKeys
    appear: Panel.Fade
    edges: Panel.TopEdge | Panel.BottomEdge | Panel.LeftEdge | Panel.RightEdge
    width: display.size.width
    height: display.size.height
    Component.onCompleted: Lines.listen()
    Connections {
        target: Lines
        property var screens: []
        property var others: []
        function onRead(line) {
            const screen = line.match(/^Monitor: (\S+) ?(.*)$/)
            const other = line.match(/^Window: (.*) \(([^()]*)\)$/)
            if (screen)
                screens.push({ line: line, name: screen[1], title: screen[2].replace("(" + screen[1] + ")", "").trim() })
            else if (other)
                others.push({ line: line, title: other[1], id: other[2] })
        }
        function onEnded() {
            root.displays = screens
            root.windows = others
            if (screens.length + others.length === 1)
                root.picked = (screens[0] ?? others[0]).line
            // The pictures come first, so that this window is not in them
            if (screens.length > 0)
                Shooter.grab()
            else
                root.ready = true
        }
    }
    Connections { target: Shooter; function onTaken() { root.ready = true } }
    onShownChanged: if (shown) body.forceActiveFocus()
    Rectangle { anchors.fill: parent; color: Qt.rgba(0, 0, 0, 0.5) }
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }
    Glass {
        anchors.centerIn: parent
        width: root.perRow * (root.each + 10) + 42
        height: Math.min(head.height + list.contentHeight + foot.height + 86, root.height - 70)
        radius: Theme.radius + 4
        shadow: Theme.shadow
        strength: Theme.blur
        Sheet { anchors.fill: parent; radius: parent.radius; dense: true }
        FocusScope {
            id: body
            anchors.fill: parent
            focus: true
            Keys.onEscapePressed: root.answer("")
            Keys.onReturnPressed: if (root.picked) root.answer(root.picked)
            Keys.onEnterPressed: if (root.picked) root.answer(root.picked)
            Row {
                id: head
                x: 26
                y: 24
                width: parent.width - 52
                spacing: 14
                Icon { id: sign; name: root.app.icon ?? "ui:cast"; fallback: "ui:cast"; size: 38; color: Theme.accent }
                Column {
                    width: parent.width - sign.width - 14
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 3
                    Txt { width: parent.width; text: root.app.name ? qsTr("What may %1 show?").arg(root.app.name) : qsTr("What do you want to share?"); px: Theme.fontSize + 5; strong: true }
                    Txt { width: parent.width; text: qsTr("Others can see it until you stop. A sign in the taskbar reminds you."); dim: true }
                }
            }
            Scroll {
                id: list
                anchors { left: parent.left; right: parent.right; top: head.bottom; topMargin: 18; bottom: foot.top; bottomMargin: 18 }
                Column {
                    x: 26
                    spacing: 12
                    Txt { visible: root.displays.length > 0 && root.windows.length > 0; text: root.displays.length > 1 ? qsTr("A whole screen") : qsTr("The whole screen"); strong: true }
                    Grid {
                        columns: root.perRow
                        spacing: 10
                        visible: root.displays.length > 0
                        Repeater {
                            model: root.displays
                            ShareTile {
                                required property var modelData
                                required property int index
                                width: root.each
                                icon: "ui:monitor"
                                title: root.displays.length > 1 ? qsTr("Screen %1").arg(index + 1) + (modelData.title ? " · " + modelData.title : "") : qsTr("Everything on your screen")
                                display: modelData.name
                                on: root.picked === modelData.line
                                onClicked: root.pick(modelData.line)
                            }
                        }
                    }
                    Txt { visible: root.windows.length > 0; topPadding: root.displays.length > 0 ? 6 : 0; text: qsTr("Only one window"); strong: true }
                    Grid {
                        columns: root.perRow
                        spacing: 10
                        Repeater {
                            model: root.windows
                            ShareTile {
                                required property var modelData
                                width: root.each
                                window: (Windows.list, Windows.shared(modelData.id))
                                icon: window?.icon ?? ""
                                title: modelData.title
                                on: root.picked === modelData.line
                                onClicked: root.pick(modelData.line)
                            }
                        }
                    }
                }
            }
            Row {
                id: foot
                anchors { right: parent.right; rightMargin: 26; bottom: parent.bottom; bottomMargin: 24 }
                spacing: 10
                Btn { text: qsTr("Cancel"); onClicked: root.answer("") }
                Btn { kind: "primary"; text: qsTr("Share"); enabled: root.picked !== ""; onClicked: root.answer(root.picked) }
            }
        }
    }
}
