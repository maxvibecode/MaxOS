import QtQuick
import MaxOS

// What is new for MaxOS and for every app
SetPage {
    id: root
    title: qsTr("Updates")
    readonly property bool nothing: Shop.updates !== null && Shop.fresh === 0 && !Shop.checking && state_ === "" && problem === ""
    note: Shop.updates === null || Shop.checking ? qsTr("Looking for updates …") : Shop.fresh === 0 ? "" : qsTr("%n update(s), %1 to download", "", Shop.fresh).arg(Shop.size(Shop.updates.reduce((a, u) => a + (u.size ?? 0), 0)) || qsTr("size unknown"))
    readonly property var everything: ({ source: "all", id: "*", name: qsTr("All updates") })
    readonly property string state_: (Shop.now, Shop.waiting, Shop.state(everything))
    readonly property string problem: Shop.trouble["all:*"] ?? ""
    readonly property var system: (Shop.updates ?? []).filter(u => u.source === "system")
    readonly property var apps: (Shop.updates ?? []).filter(u => u.source !== "system")
    Component.onCompleted: if (Shop.updates === null) Shop.check()
    heading: [
        Btn { visible: root.state_ === ""; text: qsTr("Look again"); icon: "ui:refresh"; enabled: !Shop.checking; onClicked: refresh.run(["app", "refresh"]) },
        Btn { visible: Shop.fresh > 0 && root.state_ === ""; kind: "primary"; text: qsTr("Update all"); icon: "ui:download"; onClicked: Shop.add("update", root.everything) }
    ]
    Job { id: refresh; onFinished: Shop.check() }
    Card {
        visible: root.nothing
        width: parent.width
        pad: 34
        spacing: 8
        Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "ui:check-circle"; size: 54; color: Theme.good }
        Item { width: 1; height: 4 }
        Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: qsTr("Everything is up to date"); px: Theme.fontSize + 5; strong: true }
        Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: qsTr("MaxOS, and every app from every source, looks for updates by itself."); dim: true; wrapMode: Text.WordWrap; elide: Text.ElideNone }
    }
    Card {
        visible: root.state_ !== "" || root.problem !== ""
        width: parent.width
        pad: 18
        spacing: 10
        Txt { width: parent.width; text: root.problem !== "" ? root.problem : root.state_ === "waiting" ? qsTr("Waiting for other work to finish") : Shop.step; color: root.problem !== "" ? Theme.danger : Theme.text; wrapMode: Text.WordWrap; elide: Text.ElideNone }
        Progress { visible: root.problem === ""; width: parent.width; part: root.state_ === "waiting" ? 0 : Shop.part }
        Txt { visible: root.problem === ""; width: parent.width; text: qsTr("You can go on working. If an update causes trouble, the boot menu takes MaxOS back to how it was before."); dim: true; px: Theme.fontSize - 1; wrapMode: Text.WordWrap; elide: Text.ElideNone }
    }
    SetGroup {
        visible: root.system.length > 0
        Line {
            icon: "maxos"
            title: qsTr("MaxOS")
            note: qsTr("%n update(s)", "", root.system.length) + (root.system.some(u => u.security) ? " · " + qsTr("with security fixes") : "")
            Txt { anchors.verticalCenter: parent.verticalCenter; dim: true; text: Shop.size(root.system.reduce((a, u) => a + (u.size ?? 0), 0)) }
        }
    }
    SetGroup {
        visible: root.apps.length > 0
        Repeater {
            model: root.apps
            Item {
                id: row
                required property var modelData
                readonly property string state_: (Shop.now, Shop.waiting, Shop.state(modelData))
                width: parent.width
                height: 62
                StoreIcon { id: mark; x: 16; anchors.verticalCenter: parent.verticalCenter; size: 36; app: row.modelData }
                Column {
                    anchors { left: mark.right; leftMargin: 15; right: tools.left; rightMargin: 14; verticalCenter: parent.verticalCenter }
                    spacing: 2
                    Txt { width: parent.width; text: row.modelData.name; font.weight: Font.Medium }
                    Txt { width: parent.width; text: [Shop.origins[row.modelData.source], row.modelData.version, Shop.size(row.modelData.size)].filter(t => t).join(" · "); dim: true; px: Theme.fontSize - 1 }
                }
                Row {
                    id: tools
                    anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter }
                    Progress { visible: row.state_ === "update"; width: 120; anchors.verticalCenter: parent.verticalCenter; part: Shop.part }
                    Btn { visible: row.state_ !== "update"; enabled: row.state_ !== "waiting" && root.state_ === ""; text: row.state_ === "waiting" ? qsTr("Waiting") : qsTr("Update"); onClicked: Shop.add("update", row.modelData) }
                }
                Rectangle { visible: row.y + row.height < row.parent.height - 2; anchors { bottom: parent.bottom; left: parent.left; right: parent.right; leftMargin: 66; rightMargin: 16 } height: 1; color: Theme.line; opacity: 0.6 }
            }
        }
    }
}
