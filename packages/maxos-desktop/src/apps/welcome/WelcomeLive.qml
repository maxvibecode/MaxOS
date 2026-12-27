import QtQuick
import MaxOS

Item {
    id: root
    width: parent ? parent.width : 900
    height: parent ? parent.height : 440
    property var keyboards: Region.keyboards()
    component Way: Tap {
        id: way
        property string icon
        property string title
        property string note
        property bool main: false
        width: (parent.width - 20) / 2
        height: parent.height
        label: title
        focus: main
        ringRadius: Theme.radius
        Rectangle {
            anchors.fill: parent
            radius: Theme.radius
            color: way.main ? Theme.alpha(Theme.accent, way.hovered ? 0.24 : 0.15) : way.hovered ? Theme.cardHover : Theme.card
            border { width: 1; color: way.main ? Theme.alpha(Theme.accent, 0.6) : Theme.line }
            Behavior on color { ColorAnimation { duration: Theme.ms(110) } }
        }
        Column {
            anchors { left: parent.left; right: parent.right; margins: 26; verticalCenter: parent.verticalCenter }
            spacing: 10
            Icon { name: way.icon; size: 52 }
            Item { width: 1; height: 2 }
            Txt { width: parent.width; text: way.title; px: 21; font.weight: Font.DemiBold }
            Txt { width: parent.width; text: way.note; dim: true; wrapMode: Text.WordWrap; elide: Text.ElideNone; lineHeight: 1.2 }
        }
        Icon { anchors { right: parent.right; top: parent.top; margins: 22 } name: "ui:arrow-right"; size: 20; color: way.main ? Theme.accent : Theme.textFaint }
    }
    Row {
        id: ways
        x: 40
        y: 28
        width: parent.width - 80
        height: Math.min(260, parent.height - 130)
        spacing: 20
        Way {
            icon: "org.maxos.Installer"
            main: true
            title: qsTr("Install MaxOS")
            note: qsTr("Put MaxOS on this computer: beside Windows or on the whole drive. It takes a few minutes and works without internet.")
            onClicked: { Apps.launch("org.maxos.Installer"); Qt.quit() }
        }
        Way {
            icon: "computer"
            title: qsTr("Try MaxOS first")
            note: qsTr("Everything runs from the USB drive. What you do here is forgotten at the next start. “Install MaxOS” stays on the desktop.")
            onClicked: Qt.quit()
        }
    }
    Row {
        x: 40
        anchors { top: ways.bottom; topMargin: 24 }
        width: parent.width - 80
        spacing: 12
        Icon { name: "ui:keyboard"; size: 21; color: Theme.textDim; anchors.verticalCenter: parent.verticalCenter }
        Txt { text: qsTr("Keyboard"); anchors.verticalCenter: parent.verticalCenter }
        Choice { width: 270; anchors.verticalCenter: parent.verticalCenter; options: root.keyboards; value: Prefs.get("keyboard.layouts", ["us"])[0]; onChosen: v => { value = v; Prefs.set("keyboard.layouts", [v]) } }
        Item { width: 14; height: 1 }
        Btn { anchors.verticalCenter: parent.verticalCenter; icon: Network.online ? "ui:wifi-4" : "ui:wifi-off"; text: Network.online ? qsTr("Connected") : qsTr("Connect to a network"); onClicked: Apps.run(["maxos-shell", "do", "settings:network"]) }
    }
}
