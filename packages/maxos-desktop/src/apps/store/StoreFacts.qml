import QtQuick
import MaxOS

// The numbers people want to know before they install something
Card {
    id: root
    property var app: null
    property bool full: false
    property int rating: 0
    readonly property bool free: app?.source === "system" || app?.free !== false
    readonly property var list: [
        { name: qsTr("Download"), value: Shop.size((app?.size ?? 0) + (app?.shared ?? 0)), wait: !full },
        { name: qsTr("On the disk"), value: Shop.size(app?.needs || app?.installed_size), wait: !full },
        { name: qsTr("Version"), value: (app?.version ?? "").replace(/^\d+:/, "").replace(/[+~-].*$/, "") },
        { name: qsTr("License"), value: app?.source === "windows" && !app?.license ? "" : free ? qsTr("Free software") : qsTr("Proprietary") },
        { name: qsTr("Installed last month"), value: rating > 0 ? Number(rating).toLocaleString(Qt.locale(), "f", 0) : "" }
    ].filter(f => f.value || f.wait)
    visible: list.length > 0 && app !== null
    Item {
        width: parent.width
        height: row.implicitHeight + 28 + (shared.visible ? shared.implicitHeight + 10 : 0)
        Row {
            id: row
            y: 14
            width: parent.width
            Repeater {
                model: root.list
                Item {
                    id: fact
                    required property var modelData
                    required property int index
                    width: row.width / root.list.length
                    height: 44
                    Column {
                        x: 18
                        width: parent.width - 24
                        spacing: 4
                        Txt { width: parent.width; text: fact.modelData.name; dim: true; px: Theme.fontSize - 1 }
                        Txt { width: parent.width; text: fact.modelData.value || "…"; px: Theme.fontSize + 2; font.weight: Font.DemiBold }
                    }
                    Rectangle { visible: fact.index > 0; width: 1; height: parent.height; color: Theme.line; opacity: 0.7 }
                }
            }
        }
        Txt { id: shared; visible: (root.app?.shared ?? 0) > 0; x: 18; y: row.y + row.height + 10; width: parent.width - 36; dim: true; px: Theme.fontSize - 1; text: qsTr("%1 of the download are parts that apps of this kind share. They come only once.").arg(Shop.size(root.app?.shared)); wrapMode: Text.WordWrap; elide: Text.ElideNone }
    }
}
