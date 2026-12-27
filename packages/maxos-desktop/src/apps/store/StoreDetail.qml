import QtQuick
import MaxOS

// Everything about one app: what it is, where it comes from, what it takes and what it may do
Rectangle {
    id: root
    property var first: Shop.app // what the list knew about it
    property var sources: [] // the same app from each source
    property string problem
    property bool full: false // the sources and the space they need are known
    property string chosen: "" // source that somebody picked
    readonly property var app: sources.find(s => s.source === chosen) ?? sources.find(s => Shop.here(s)) ?? sources[0] ?? first
    // Pictures and words come from the catalog that has the most of them
    readonly property var face: sources.find(s => s.source === "flatpak") ?? sources.find(s => s.source === "windows") ?? app
    readonly property string state_: (Shop.now, Shop.waiting, Shop.changed, Shop.state(app))
    readonly property bool working: ["install", "remove", "update", "waiting"].includes(state_)
    readonly property string trouble: Shop.trouble[Shop.key(app)] ?? ""
    readonly property int edge: width > 700 ? 36 : 18
    color: Theme.window
    onFirstChanged: Qt.callLater(load)
    function load() {
        if (!first)
            return
        sources = []
        chosen = /\.flatpakref$/i.test(first.file ?? "") ? "flatpak" : "" // from Flathub's website: that one is meant
        problem = ""
        full = false
        scroll.contentY = 0
        loader.stop()
        loader.run(first.file ? ["app", "about", first.file] : ["app", "about", "--from", first.source, first.id])
    }
    Job {
        id: loader
        onLine: text => {
            let said
            try { said = JSON.parse(text) } catch (e) { return }
            if (Array.isArray(said))
                root.sources = said
        }
        onFinished: (code, output, error) => { root.full = true; if (code !== 0 && root.sources.length === 0) root.problem = error.trim() }
    }
    MouseArea { anchors.fill: parent } // clicks don't reach the page behind
    Scroll {
        id: scroll
        anchors.fill: parent
        Item {
            width: parent.width
            height: column.y + column.implicitHeight + 40
            Column {
                id: column
                x: root.edge
                y: 26
                width: Math.min(980, parent.width - root.edge * 2)
                spacing: 24
                Btn { kind: "subtle"; icon: "ui:arrow-left"; text: qsTr("Back"); onClicked: Shop.look(null); x: -10 }
                Item {
                    width: parent.width
                    height: Math.max(104, names.implicitHeight)
                    StoreIcon { id: mark; size: 104; app: root.face ?? root.first }
                    Column {
                        id: names
                        anchors { left: mark.right; leftMargin: 24; right: parent.right; verticalCenter: parent.verticalCenter }
                        spacing: 4
                        Txt { width: parent.width; text: root.face?.name ?? ""; px: Theme.fontSize + 16; strong: true; wrapMode: Text.WordWrap; maximumLineCount: 2 }
                        Row {
                            visible: (root.face?.developer ?? "") !== ""
                            spacing: 6
                            Txt { text: root.face?.developer ?? ""; dim: true }
                            Icon { visible: root.first?.verified === true; name: "ui:shield-check"; size: 16; color: Theme.good; anchors.verticalCenter: parent.verticalCenter }
                            Txt { visible: root.first?.verified === true; text: qsTr("Published by its makers"); dim: true; px: Theme.fontSize - 1; anchors.verticalCenter: parent.verticalCenter }
                        }
                        Txt { width: parent.width; text: root.face?.summary ?? ""; px: Theme.fontSize + 1; wrapMode: Text.WordWrap; maximumLineCount: 3; topPadding: 3 }
                    }
                }
                StoreAction { width: parent.width; app: root.app; state_: root.state_; ready: root.sources.length > 0; trouble: root.trouble || root.problem }
                // Where it comes from
                Column {
                    visible: root.sources.length > 1
                    width: parent.width
                    spacing: 9
                    Txt { text: qsTr("Choose where it comes from"); strong: true; px: Theme.fontSize + 1 }
                    Row {
                        id: choice
                        width: parent.width
                        spacing: 12
                        Repeater {
                            model: root.sources
                            Tap {
                                id: source
                                required property var modelData
                                readonly property bool on: root.app?.source === modelData.source
                                width: (choice.width - (root.sources.length - 1) * choice.spacing) / root.sources.length
                                height: facts.implicitHeight + 28
                                label: Shop.origins[modelData.source]
                                ringRadius: Theme.radius
                                enabled: !root.working
                                onClicked: root.chosen = modelData.source
                                Accessible.role: Accessible.RadioButton
                                Accessible.checked: on
                                Rectangle { anchors.fill: parent; radius: Theme.radius; color: source.on ? Theme.alpha(Theme.accent, 0.13) : source.hovered ? Theme.cardHover : Theme.card; border { width: source.on ? 2 : 1; color: source.on ? Theme.accent : Theme.line } }
                                Column {
                                    id: facts
                                    x: 16
                                    y: 14
                                    width: parent.width - 32
                                    spacing: 3
                                    Txt { width: parent.width; text: source.label + (Shop.here(source.modelData) ? " · " + qsTr("installed") : ""); font.weight: Font.DemiBold }
                                    Txt { width: parent.width; text: qsTr("Version %1").arg((source.modelData.version ?? "").replace(/^\d+:/, "").replace(/[+~-].*$/, "")); px: Theme.fontSize - 1 }
                                    Txt { width: parent.width; text: ({ system: qsTr("Small, and updated together with MaxOS"), flatpak: qsTr("Newest version, kept apart from the system"), windows: qsTr("Runs in the Windows layer") })[source.modelData.source] ?? ""; dim: true; px: Theme.fontSize - 1; wrapMode: Text.WordWrap; elide: Text.ElideNone }
                                }
                            }
                        }
                    }
                }
                StoreFacts { width: parent.width; app: root.app; full: root.full; rating: root.first?.installs ?? 0 }
                StoreShots { width: parent.width; shots: root.face?.screenshots ?? [] }
                Column {
                    visible: story.text !== ""
                    width: parent.width
                    spacing: 9
                    Txt { text: qsTr("About this app"); strong: true; px: Theme.fontSize + 3 }
                    Txt { id: story; width: Math.min(parent.width, 780); textFormat: root.face?.source === "flatpak" ? Text.StyledText : Text.PlainText; text: root.face?.description ?? ""; wrapMode: Text.WordWrap; elide: Text.ElideNone; lineHeight: 1.18 }
                }
                SetGroup {
                    visible: (root.app?.may ?? []).length > 0
                    title: root.app?.source === "flatpak" ? qsTr("This app may") : qsTr("What it can reach")
                    Repeater { model: root.app?.may ?? []; Line { required property var modelData; icon: modelData.icon; title: root.app.source === "flatpak" ? modelData.text : qsTr("Your files and devices"); note: root.app.source === "flatpak" ? "" : modelData.text; implicitHeight: 46; Icon { visible: parent.parent.modelData?.much === true; name: "ui:warning"; size: 17; color: Theme.warn } } }
                }
                Row {
                    spacing: 8
                    Btn { visible: (root.face?.homepage ?? "").startsWith("http"); icon: "ui:external"; text: qsTr("Website"); onClicked: Apps.open(root.face.homepage) }
                    Btn { visible: root.face?.source === "flatpak"; icon: "ui:external"; text: qsTr("On Flathub"); onClicked: Apps.open("https://flathub.org/apps/" + root.face.id) }
                }
            }
        }
    }
}
