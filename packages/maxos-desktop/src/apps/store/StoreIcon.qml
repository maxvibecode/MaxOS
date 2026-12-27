import QtQuick
import MaxOS

// The picture of an app: its own from the web, the one of the system, or a letter on a colored tile
Item {
    id: root
    property var app: null
    property int size: 48
    implicitWidth: size
    implicitHeight: size
    readonly property string address: app?.icon ?? ""
    readonly property string letter: ((app?.name ?? "").replace(/[^\p{L}\p{N}]/gu, "")[0] ?? "?").toUpperCase()
    readonly property real hue: { let n = 0; for (const c of app?.name ?? "") n = (n * 31 + c.charCodeAt(0)) % 360; return n / 360 }
    Picture { id: web; anchors.fill: parent; whole: true; source: root.address.startsWith("https://") ? root.address : "" }
    Icon { id: own; anchors.centerIn: parent; size: root.size; name: web.ready ? "" : root.address !== "" && !root.address.startsWith("https://") ? root.address : (root.app?.id ?? ""); visible: found && !web.ready }
    Rectangle {
        anchors { fill: parent; margins: Math.round(root.size * 0.06) }
        visible: !web.ready && !own.visible
        radius: Math.round(root.size * 0.22)
        color: Qt.hsla(root.hue, 0.42, Theme.dark ? 0.40 : 0.48, root.address.startsWith("https://") ? 0.35 : 1)
        Txt { anchors.centerIn: parent; text: root.letter; color: "#ffffff"; strong: true; px: Math.round(root.size * 0.46); visible: !root.address.startsWith("https://") }
    }
}
