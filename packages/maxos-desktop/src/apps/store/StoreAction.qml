import QtQuick
import MaxOS

// Install, open, remove, and how far that is
Column {
    id: root
    property var app: null
    property string state_
    property bool ready: false
    property string trouble
    readonly property bool own: (app?.id ?? "").startsWith("maxos-") // MaxOS itself
    spacing: 12
    Row {
        visible: ["", "here"].includes(root.state_)
        spacing: 10
        Btn { visible: root.state_ === ""; kind: "primary"; icon: "ui:download"; text: root.app?.file ? qsTr("Install this file") : qsTr("Install"); enabled: root.ready; implicitHeight: 40; pad: 24; onClicked: Shop.add("install", root.app) }
        Btn { visible: root.state_ === "here"; kind: "primary"; icon: "ui:play"; text: qsTr("Open"); implicitHeight: 40; pad: 24; onClicked: Shop.open(root.app) }
        Btn { visible: root.state_ === "here" && !root.own; icon: "ui:trash"; text: qsTr("Remove"); implicitHeight: 40; onClicked: sure.open() }
    }
    Column {
        visible: ["install", "remove", "update", "waiting"].includes(root.state_)
        width: Math.min(460, parent.width)
        spacing: 9
        Item {
            width: parent.width
            height: Math.max(word.implicitHeight, 32)
            Txt { id: word; anchors { left: parent.left; right: stop.visible ? stop.left : parent.right; verticalCenter: parent.verticalCenter } text: root.state_ === "waiting" ? qsTr("Waiting for other work to finish") : Shop.step }
            Btn { id: stop; visible: root.state_ === "waiting"; anchors { right: parent.right; verticalCenter: parent.verticalCenter } text: qsTr("Cancel"); onClicked: Shop.forget(root.app) }
        }
        Progress { width: parent.width; part: root.state_ === "waiting" ? 0 : Shop.part }
    }
    Row {
        visible: root.app?.file !== undefined && root.state_ === ""
        width: parent.width
        spacing: 9
        Icon { id: careful; name: "ui:warning"; size: 18; color: Theme.warn }
        Txt { width: parent.width - 27; text: qsTr("This file does not come from a catalog, so nobody has checked it. Install it only if you trust the place you got it from."); wrapMode: Text.WordWrap; elide: Text.ElideNone }
    }
    Txt { visible: root.trouble !== ""; width: parent.width; text: root.trouble; color: Theme.danger; wrapMode: Text.WordWrap; elide: Text.ElideNone }
    Ask {
        id: sure
        icon: "ui:trash"
        danger: true
        title: qsTr("Remove %1?").arg(root.app?.name ?? "")
        text: qsTr("Files you made with it stay.")
        accept: qsTr("Remove")
        onAccepted: Shop.add("remove", root.app)
    }
}
