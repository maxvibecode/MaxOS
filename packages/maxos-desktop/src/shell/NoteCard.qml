import QtQuick
import MaxOS

// One notification, in the list and as a popup
Item {
    id: root
    required property var note // the model's row
    property bool popup: false
    property bool open: popup
    implicitHeight: column.implicitHeight + 26
    signal used()
    property int minute: 0
    Timer { interval: 30000; repeat: true; running: !root.popup; onTriggered: root.minute++ }

    Rectangle {
        visible: !root.popup
        anchors.fill: parent
        radius: Theme.radius
        color: area.containsMouse ? Theme.cardHover : Theme.card
        border { width: 1; color: Theme.line }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton | Qt.MiddleButton
        onClicked: mouse => {
            if (mouse.button === Qt.MiddleButton) {
                Notifications.dismiss(root.note.noteId)
                return
            }
            Notifications.activate(root.note.noteId)
            root.used()
        }
    }
    Column {
        id: column
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14; topMargin: 12 }
        spacing: 8
        Item {
            width: parent.width
            height: 18
            Icon { id: icon; size: 17; name: root.note.appIcon; fallback: "ui:bell"; color: Theme.textDim; anchors.verticalCenter: parent.verticalCenter }
            Txt { anchors { left: icon.right; leftMargin: 8; right: time.left; rightMargin: 8; verticalCenter: parent.verticalCenter } text: root.note.app; dim: true; px: Theme.fontSize - 2 }
            Txt { id: time; anchors { right: shut.left; rightMargin: 4; verticalCenter: parent.verticalCenter } visible: !root.popup; text: (root.minute, Finder.ago(root.note.time)); dim: true; px: Theme.fontSize - 2 }
            Btn {
                id: shut
                anchors { right: parent.right; rightMargin: -6; verticalCenter: parent.verticalCenter }
                kind: "subtle"
                icon: "ui:close"
                px: 10
                implicitHeight: 24
                opacity: area.containsMouse || hovered ? 1 : 0.55
                tip: root.popup ? "" : qsTr("Remove")
                onClicked: root.popup ? Notifications.hidePopup(root.note.noteId) : Notifications.dismiss(root.note.noteId)
            }
        }
        Item {
            width: parent.width
            height: Math.max(texts.implicitHeight, picture.visible ? 52 : 0)
            Icon { id: picture; visible: found && !!root.note.image; size: 52; radius: Theme.radiusS; image: root.note.image ?? undefined }
            Column {
                id: texts
                anchors { left: picture.visible ? picture.right : parent.left; leftMargin: picture.visible ? 12 : 0; right: parent.right }
                spacing: 3
                Txt { width: parent.width; text: root.note.title; font.weight: Font.DemiBold; wrapMode: Text.Wrap; maximumLineCount: 2 }
                Txt {
                    width: parent.width
                    visible: text !== ""
                    text: root.note.body
                    textFormat: Text.StyledText
                    dim: true
                    wrapMode: Text.Wrap
                    maximumLineCount: root.open ? 6 : 3
                    lineHeight: 1.12
                    onLinkActivated: link => Apps.open(link)
                }
            }
        }
        Progress { visible: root.note.progress >= 0; width: parent.width; part: root.note.progress / 100 }
        Row {
            visible: root.note.actions.length > 0
            width: parent.width
            spacing: 8
            Repeater {
                model: root.note.actions.slice(0, 3)
                Btn {
                    required property var modelData
                    width: (parent.width - 8 * (Math.min(3, root.note.actions.length) - 1)) / Math.min(3, root.note.actions.length)
                    text: modelData.label
                    onClicked: { Notifications.activate(root.note.noteId, modelData.id); root.used() }
                }
            }
        }
    }
}
