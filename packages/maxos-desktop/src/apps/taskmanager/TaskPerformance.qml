import QtQuick
import MaxOS

Item {
    id: root
    property string chosen: "cpu"
    property bool cores: false
    readonly property var now: Meter.list.find(m => m.id === chosen) ?? Meter.list[0] ?? null
    readonly property bool slim: width < 640
    function tint(kind) { return ({ cpu: Theme.accent, memory: Theme.accent2, disk: "#5fd38d", net: "#ffb35c", gpu: "#ff7ab8" })[kind] ?? Theme.accent }
    ListView {
        id: list
        x: 12
        y: 12
        width: root.slim ? 150 : 236
        height: parent.height - 24
        clip: true
        spacing: 4
        boundsBehavior: Flickable.StopAtBounds
        model: Meter.list.length
        delegate: Tap {
            id: entry
            required property int index
            readonly property var meter: Meter.list[index] ?? null
            readonly property bool on: root.now !== null && meter !== null && root.now.id === meter.id
            width: list.width
            height: 68
            label: meter?.name ?? ""
            onClicked: root.chosen = meter.id
            Rectangle { anchors.fill: parent; radius: Theme.radiusM; color: entry.on ? Theme.cardHover : entry.hovered ? Theme.card : "transparent" }
            Graph { id: mini; visible: !root.slim; x: 10; anchors.verticalCenter: parent.verticalCenter; width: 68; height: 44; values: entry.meter?.history ?? []; peak: entry.meter?.top ?? 1; color: root.tint(entry.meter?.kind) }
            Rectangle { visible: mini.visible; x: mini.x; y: mini.y; width: mini.width; height: mini.height; color: "transparent"; border { width: 1; color: Theme.alpha(root.tint(entry.meter?.kind), 0.5) } }
            Column {
                anchors { left: mini.visible ? mini.right : parent.left; leftMargin: 12; right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
                spacing: 2
                Txt { width: parent.width; text: entry.meter?.name ?? ""; font.weight: Font.DemiBold }
                Txt { width: parent.width; text: entry.meter?.text ?? ""; dim: true; px: Theme.fontSize - 1; font.features: { "tnum": 1 } }
            }
        }
    }
    Item {
        anchors { left: list.right; leftMargin: 22; right: parent.right; rightMargin: 24; top: parent.top; topMargin: 18; bottom: parent.bottom; bottomMargin: 20 }
        visible: root.now !== null
        Txt { id: name; text: root.now?.name ?? ""; px: Theme.fontSize + 11; strong: true }
        Txt { anchors { right: parent.right; left: name.right; leftMargin: 20; baseline: name.baseline } horizontalAlignment: Text.AlignRight; text: root.now?.detail ?? ""; dim: true; px: Theme.fontSize + 1 }
        Row {
            id: sub
            anchors { top: name.bottom; topMargin: 8 }
            width: parent.width
            height: 30
            Txt { width: parent.width - (each.visible ? each.width : 0); anchors.verticalCenter: parent.verticalCenter; text: root.now?.kind === "net" ? qsTr("Last minute, up to %1/s. Dashed: sending").arg(Drives.size(root.now.top)) : qsTr("Last minute, up to 100 %"); dim: true; px: Theme.fontSize - 1 }
            Btn { id: each; visible: root.now?.kind === "cpu" && Meter.cores.length > 1; implicitHeight: 28; text: root.cores ? qsTr("One graph") : qsTr("Each core"); onClicked: root.cores = !root.cores }
        }
        Item {
            id: plate
            anchors { top: sub.bottom; topMargin: 8; bottom: facts.top; bottomMargin: 20; left: parent.left; right: parent.right }
            readonly property bool split: root.now?.kind === "cpu" && root.cores
            Rectangle { anchors.fill: parent; visible: !plate.split; color: Theme.field; radius: Theme.radiusS; border { width: 1; color: Theme.alpha(root.tint(root.now?.kind), 0.5) } }
            Graph { anchors { fill: parent; margins: 1 } visible: !plate.split; values: root.now?.history ?? []; second: root.now?.history2 ?? []; peak: root.now?.top ?? 1; color: root.tint(root.now?.kind); grid: Theme.alpha(Theme.text, 0.06) }
            Grid {
                id: grid
                visible: plate.split
                anchors.fill: parent
                readonly property int n: Meter.cores.length
                columns: Math.ceil(Math.sqrt(n * 1.4))
                rows: Math.ceil(n / columns)
                spacing: 6
                Repeater {
                    model: plate.split ? grid.n : 0
                    Rectangle {
                        id: core
                        required property int index
                        readonly property real use: Meter.cores[index] ?? 0
                        width: (grid.width - grid.spacing * (grid.columns - 1)) / grid.columns
                        height: (grid.height - grid.spacing * (grid.rows - 1)) / grid.rows
                        radius: Theme.radiusS
                        color: Theme.field
                        clip: true
                        border { width: 1; color: Theme.alpha(Theme.accent, 0.4) }
                        Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 1 } height: (parent.height - 2) * core.use; radius: Theme.radiusS; color: Theme.alpha(Theme.accent, 0.42); Behavior on height { NumberAnimation { duration: Theme.ms(300) } } }
                        Txt { anchors.centerIn: parent; text: Math.round(core.use * 100) + " %"; px: Theme.fontSize - 1; font.features: { "tnum": 1 } }
                    }
                }
            }
        }
        Flow {
            id: facts
            anchors { bottom: parent.bottom; left: parent.left; right: parent.right }
            spacing: 0
            Repeater {
                model: root.now?.facts.length ?? 0
                Column {
                    required property int index
                    readonly property var fact: root.now?.facts[index] ?? null
                    width: Math.max(150, facts.width / Math.min(4, Math.floor(facts.width / 150)))
                    height: 54
                    spacing: 2
                    Txt { text: parent.fact?.label ?? ""; dim: true; px: Theme.fontSize - 1 }
                    Txt { width: parent.width - 10; text: parent.fact?.value ?? ""; px: Theme.fontSize + 4; font.weight: Font.Medium; font.features: { "tnum": 1 } }
                }
            }
        }
    }
}
