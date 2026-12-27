import QtQuick
import MaxOS

// The first page: something worth a look, then what many people use
Scroll {
    id: root
    property var lists: null
    property string problem
    readonly property var picks: lists?.picks ?? []
    property int at: 0
    readonly property var pick: picks[at] ?? null
    readonly property int edge: width > 700 ? 32 : 16
    function load() { problem = ""; loader.run(["app", "browse", "front"]) }
    Component.onCompleted: load()
    Job {
        id: loader
        onFinished: (code, output, error) => {
            if (code === 0)
                root.lists = JSON.parse(output)
            else
                root.problem = error.trim()
        }
    }
    // A color that white text is readable on
    function deep(color) {
        const c = Qt.color(color || "#2b4a8c")
        return Qt.hsla(Math.max(0, c.hslHue), Math.min(0.62, c.hslSaturation), Math.min(0.24, Math.max(0.16, c.hslLightness)), 1)
    }
    StoreTrouble { width: parent.width; height: visible ? root.height : 0; visible: root.problem !== ""; text: root.problem; onAgain: root.load() }
    Item {
        visible: root.problem === ""
        width: parent.width
        height: column.y + column.implicitHeight + 34
        Rectangle {
            id: hero
            visible: root.lists === null || root.picks.length > 0
            x: root.edge
            y: 26
            width: parent.width - root.edge * 2
            height: visible ? Math.round(Math.max(236, Math.min(300, width * 0.30))) : 0
            radius: Theme.radius + 4
            color: root.pick ? root.deep(root.pick.color) : Theme.card
            Behavior on color { ColorAnimation { duration: Theme.ms(260) } }
            Item {
                id: scene
                anchors.fill: parent
                visible: root.pick !== null
                readonly property bool wide: width > 700
                Column {
                    x: 34
                    anchors.verticalCenter: parent.verticalCenter
                    width: scene.wide ? parent.width * 0.42 : parent.width - 68
                    spacing: 9
                    Txt { text: qsTr("Worth a look this week"); color: "#ffffff"; opacity: 0.72; px: Theme.fontSize - 1; font.weight: Font.Medium }
                    Row {
                        spacing: 16
                        width: parent.width
                        StoreIcon { size: 68; app: root.pick }
                        Column {
                            anchors.verticalCenter: parent.verticalCenter
                            width: parent.width - 84
                            spacing: 2
                            Txt { width: parent.width; text: root.pick?.name ?? ""; color: "#ffffff"; px: Theme.fontSize + 13; strong: true }
                            Txt { width: parent.width; text: root.pick?.developer ?? ""; color: "#ffffff"; opacity: 0.72; px: Theme.fontSize - 1 }
                        }
                    }
                    Txt { width: parent.width; text: root.pick?.summary ?? ""; color: "#ffffff"; opacity: 0.92; px: Theme.fontSize + 1; wrapMode: Text.WordWrap; maximumLineCount: 2 }
                    Item { width: 1; height: 2 }
                    Tap {
                        width: see.implicitWidth + 36
                        height: 36
                        label: qsTr("Take a look")
                        onClicked: Shop.look(root.pick)
                        Rectangle { anchors.fill: parent; radius: Theme.radiusM; color: parent.pressed ? "#d8dce6" : parent.hovered ? "#ffffff" : "#eef1f7" }
                        Txt { id: see; anchors.centerIn: parent; text: parent.label; color: "#12151c"; font.weight: Font.DemiBold }
                    }
                }
                Picture {
                    visible: scene.wide
                    anchors { right: parent.right; rightMargin: 34; verticalCenter: parent.verticalCenter }
                    width: parent.width * 0.44
                    height: parent.height - 56
                    whole: true
                    radius: Theme.radiusM
                    source: root.pick?.screenshots?.[0] ?? ""
                }
            }
            Row {
                visible: root.picks.length > 1
                anchors { bottom: parent.bottom; bottomMargin: 9; horizontalCenter: parent.horizontalCenter }
                spacing: 2
                Repeater {
                    model: root.picks
                    Tap {
                        id: dot
                        required property var modelData
                        required property int index
                        width: 20
                        height: 18
                        label: modelData.name
                        onClicked: root.at = index
                        Rectangle { anchors.centerIn: parent; width: dot.index === root.at ? 14 : 6; height: 6; radius: 3; color: "#ffffff"; opacity: dot.index === root.at ? 0.95 : dot.hovered ? 0.7 : 0.42; Behavior on width { NumberAnimation { duration: Theme.ms(140) } } }
                    }
                }
            }
        }
        Column {
            id: column
            x: root.edge
            width: parent.width - root.edge * 2
            y: hero.visible ? hero.y + hero.height + 30 : 26
            spacing: 32
            StoreGrid { title: qsTr("Popular"); more: "kind:popular"; rows: 3; apps: root.lists?.popular ?? null }
            StoreGrid { title: qsTr("On the rise"); more: "kind:trending"; rows: 2; apps: root.lists?.trending ?? null }
            StoreGrid { title: qsTr("New"); more: "kind:new"; rows: 2; apps: root.lists?.new ?? null }
        }
    }
}
