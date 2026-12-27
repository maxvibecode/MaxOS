import QtQuick
import MaxOS

// The window of a MaxOS app. Title bar, blur and shadow come from the window manager.
Window {
    id: root
    default property alias content: body.data
    property alias body: body
    width: 1000
    height: 680
    minimumWidth: 420
    minimumHeight: 340
    visible: true
    color: Theme.window
    Item { id: body; anchors.fill: parent; focus: true }
    Rectangle {
        id: hint
        z: 3000
        visible: KeyWatch.tipOwner !== null && words.text !== ""
        width: words.width + 22
        height: words.implicitHeight + 13
        radius: Theme.radiusM
        color: Theme.dark ? Qt.lighter(Theme.solid, 1.55) : "#ffffff"
        border { width: 1; color: Theme.line }
        Txt { id: words; x: 11; anchors.verticalCenter: parent.verticalCenter; width: Math.min(implicitWidth, 340); wrapMode: Text.WordWrap; elide: Text.ElideNone; px: Theme.fontSize - 1 }
    }
    Connections {
        target: KeyWatch
        function onTipRequested(owner, text) {
            if (owner.Window.window !== root)
                return
            words.text = text
            const p = owner.mapToItem(null, owner.width / 2, 0)
            hint.x = Math.max(6, Math.min(p.x - hint.width / 2, root.width - hint.width - 6))
            hint.y = p.y - hint.height - 7 >= 6 ? p.y - hint.height - 7 : p.y + owner.height + 7
        }
    }
}
