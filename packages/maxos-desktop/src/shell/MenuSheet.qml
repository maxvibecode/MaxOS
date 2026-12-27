import QtQuick
import MaxOS

Panel {
    id: root
    property var entries: []
    property point at: Qt.point(0, 0)
    property bool up: false
    property bool child: false
    property int current: -1
    property int openRow: -1
    readonly property bool marks: entries.some(e => e.checked !== undefined)
    readonly property bool icons: entries.some(e => e.icon || e.image)
    signal back()

    layer: Panel.Overlay
    scope: "maxos-menu"
    reserve: -1
    keyboard: Panel.OnClick
    appear: Panel.Fade
    edges: Panel.TopEdge | Panel.LeftEdge
    width: Math.max(180, Math.min(420, widest.width + 32 + (icons ? 30 : 0) + (marks ? 24 : 0) + 34))
    height: Math.min(column.implicitHeight + 12, display.size.height - 16)
    marginLeft: Math.max(8, Math.min(at.x, display.size.width - width - 8))
    marginTop: {
        const y = up ? at.y - height - 6 : at.y
        return Math.max(8, Math.min(y, display.size.height - height - 8))
    }
    onShownChanged: { current = -1; openRow = -1; if (shown) keys.forceActiveFocus() }

    TextMetrics {
        id: widest
        font.family: Theme.font
        font.pixelSize: Theme.fontSize
        text: root.entries.reduce((a, e) => (e.text ?? "").length > a.length ? e.text : a, "") + "  "
    }
    function pick(e) {
        if (!e || e.separator || e.enabled === false || e.children)
            return
        Ctl.close()
        e.action?.()
    }
    function step(by) {
        for (let i = 0, at = current; i < entries.length; i++) {
            at = (at + by + entries.length) % entries.length
            if (!entries[at].separator && entries[at].enabled !== false) {
                current = at
                return
            }
        }
    }

    Glass {
        anchors.fill: parent
        radius: Theme.radiusM + 3
        shadow: Theme.shadow * 0.8
        strength: Theme.blur
        Sheet { anchors.fill: parent; radius: parent.radius; dense: true }
        Item {
            id: keys
            anchors.fill: parent
            focus: true
            Keys.onUpPressed: root.step(-1)
            Keys.onDownPressed: root.step(1)
            Keys.onReturnPressed: root.pick(root.entries[root.current])
            Keys.onEnterPressed: root.pick(root.entries[root.current])
            Keys.onRightPressed: if (root.entries[root.current]?.children) root.openRow = root.current
            Keys.onLeftPressed: root.child ? root.back() : undefined
            Keys.onEscapePressed: root.child ? root.back() : Ctl.close()
        }
        Flickable {
            id: view
            anchors { fill: parent; margins: 6 }
            contentHeight: column.implicitHeight
            interactive: contentHeight > height + 1
            clip: interactive
            Column {
                id: column
                width: parent.width
                Repeater {
                    model: root.entries
                    Item {
                        id: item
                        required property int index
                        required property var modelData
                        readonly property bool usable: modelData.enabled !== false
                        readonly property bool on: root.current === index || root.openRow === index
                        width: column.width
                        height: modelData.separator ? 9 : Math.max(32, Theme.fontSize + 19)
                        Rectangle {
                            visible: !!item.modelData.separator
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 8 }
                            height: 1
                            color: Theme.line
                        }
                        Rectangle {
                            anchors.fill: parent
                            visible: item.on && item.usable && !item.modelData.separator
                            radius: Theme.radiusM - 1
                            color: Theme.cardHover
                        }
                        Row {
                            visible: !item.modelData.separator
                            anchors { left: parent.left; leftMargin: 10; verticalCenter: parent.verticalCenter }
                            spacing: 11
                            opacity: item.usable ? 1 : 0.42
                            Icon {
                                visible: root.marks
                                size: 15
                                anchors.verticalCenter: parent.verticalCenter
                                name: item.modelData.checked ? "ui:check" : ""
                                color: Theme.accent
                            }
                            Icon {
                                visible: root.icons
                                size: 18
                                anchors.verticalCenter: parent.verticalCenter
                                name: item.modelData.icon ?? ""
                                image: item.modelData.image
                                color: item.modelData.danger ? Theme.danger : Theme.textDim
                            }
                            Txt {
                                anchors.verticalCenter: parent.verticalCenter
                                width: Math.min(implicitWidth, column.width - x - 28)
                                text: item.modelData.text ?? ""
                                color: item.modelData.danger ? Theme.danger : Theme.text
                            }
                        }
                        Icon {
                            visible: !!item.modelData.children
                            anchors { right: parent.right; rightMargin: 7; verticalCenter: parent.verticalCenter }
                            name: "ui:chevron-right"
                            size: 15
                            color: Theme.textDim
                        }
                        MouseArea {
                            anchors.fill: parent
                            hoverEnabled: true
                            enabled: !item.modelData.separator
                            onEntered: { root.current = item.index; hover.restart() }
                            onExited: if (root.current === item.index && root.openRow !== item.index) root.current = -1
                            onClicked: item.modelData.children ? root.openRow = item.index : root.pick(item.modelData)
                        }
                        Timer { id: hover; interval: 180; onTriggered: if (root.current === item.index) root.openRow = item.modelData.children ? item.index : -1 }
                    }
                }
            }
        }
    }
    Loader {
        active: root.shown && root.openRow >= 0
        source: active ? "MenuSheet.qml" : ""
        onLoaded: {
            const row = column.children[root.openRow]
            const p = root.onDisplay(row, 0, 0)
            item.child = true
            item.display = root.display
            item.entries = root.entries[root.openRow].children
            const right = p.x + root.width - 4
            item.at = Qt.point(right + item.width > root.display.size.width ? p.x - item.width : right, p.y - 6)
            item.back.connect(() => root.openRow = -1)
            item.shown = true
        }
    }
}
