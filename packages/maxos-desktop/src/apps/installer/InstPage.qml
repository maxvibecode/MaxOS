import QtQuick
import MaxOS

// The frame of one step: a heading, a line of explanation and what there is to do
Item {
    id: root
    property string title
    property string note
    property bool ready: true
    property bool danger: false
    property string accept: qsTr("Next")
    property string hint
    default property alias content: inner.data
    // Brings something that just opened into view
    function reveal(item) { glide.to = Math.max(0, Math.min(item.mapToItem(area.contentItem, 0, 0).y - 12, area.contentHeight - area.height)); glide.restart() }
    width: parent ? parent.width : 700
    height: parent ? parent.height : 600
    Column {
        id: head
        x: 32
        y: 28
        width: parent.width - 64
        spacing: 6
        Txt { width: parent.width; text: root.title; px: 26; font.weight: Font.DemiBold; wrapMode: Text.WordWrap; elide: Text.ElideNone }
        Txt { width: parent.width; visible: root.note !== ""; text: root.note; dim: true; px: Theme.fontSize + 1; wrapMode: Text.WordWrap; elide: Text.ElideNone }
    }
    NumberAnimation { id: glide; target: area; property: "contentY"; duration: Theme.ms(260); easing.type: Easing.OutCubic }
    Scroll {
        id: area
        anchors { left: parent.left; right: parent.right; top: head.bottom; topMargin: 20; bottom: parent.bottom }
        Item {
            width: area.width
            height: inner.implicitHeight + 28
            Column { id: inner; x: 32; y: 2; width: parent.width - 64; spacing: 14 }
        }
    }
}
