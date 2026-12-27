import QtQuick
import MaxOS

Flyout {
    id: root
    name: "clipboard"
    align: "end"
    panelWidth: 360
    panelHeight: 520
    onOpening: { list.currentIndex = 0; list.positionViewAtBeginning(); list.forceActiveFocus() }
    function use(row) {
        Clipboard.use(row)
        Ctl.close()
        Typist.paste(160)
    }
    Txt { id: head; x: 20; y: 16; height: 30; text: qsTr("Clipboard"); strong: true; px: Theme.fontSize + 1 }
    Btn { visible: Clipboard.count > 0; anchors { right: parent.right; rightMargin: 14; verticalCenter: head.verticalCenter } kind: "subtle"; text: qsTr("Clear all"); px: Theme.fontSize - 1; onClicked: Clipboard.clear() }
    Column {
        anchors.centerIn: parent
        visible: Clipboard.count === 0
        spacing: 10
        Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "ui:clipboard"; size: 34; color: Theme.textFaint }
        Txt { text: qsTr("Things you copy appear here"); dim: true }
    }
    ListView {
        id: list
        anchors { fill: parent; margins: 14; topMargin: 54 }
        clip: true
        spacing: 8
        model: Clipboard
        boundsBehavior: Flickable.StopAtBounds
        pixelAligned: true
        keyNavigationEnabled: true
        focus: true
        Keys.onReturnPressed: root.use(currentIndex)
        Keys.onDeletePressed: Clipboard.remove(currentIndex)
        delegate: Tap {
            id: item
            required property int index
            required property var model
            readonly property bool hasPicture: picture.found && !!model.picture
            width: list.width
            height: hasPicture ? 120 : Math.min(100, Math.max(48, label1.implicitHeight + 24))
            label: model.text
            focusable: false
            onClicked: root.use(index)
            Rectangle { anchors.fill: parent; radius: Theme.radiusM; color: item.pressed ? Theme.cardPressed : item.hovered || item.ListView.isCurrentItem ? Theme.cardHover : Theme.card; border { width: 1; color: Theme.line } }
            Icon { id: picture; visible: item.hasPicture; anchors { left: parent.left; top: parent.top; bottom: parent.bottom; right: parent.right; margins: 10; rightMargin: 44 } image: item.model.picture ?? undefined }
            Icon { id: fileMark; visible: item.model.files; x: 12; anchors.verticalCenter: parent.verticalCenter; name: "ui:file"; size: 18; color: Theme.textDim }
            Txt { id: label1; visible: !item.hasPicture; anchors { left: parent.left; leftMargin: fileMark.visible ? 40 : 14; right: parent.right; rightMargin: 44; verticalCenter: parent.verticalCenter } text: item.model.text.trim(); wrapMode: Text.Wrap; maximumLineCount: 4; lineHeight: 1.1 }
            Column {
                anchors { right: parent.right; rightMargin: 6; top: parent.top; topMargin: 6 }
                Btn { visible: item.hovered || hovered || item.model.pinned; kind: "subtle"; implicitHeight: 28; px: 11; focusable: false; icon: item.model.pinned ? "ui:unpin" : "ui:pin"; checked: item.model.pinned; onClicked: Clipboard.pin(item.index, !item.model.pinned) }
                Btn { visible: (item.hovered || hovered) && item.height > 70; kind: "subtle"; implicitHeight: 28; px: 11; focusable: false; icon: "ui:trash"; onClicked: Clipboard.remove(item.index) }
            }
        }
        Wheel { view: list }
        ScrollMark { parent: list; view: list }
    }
}
