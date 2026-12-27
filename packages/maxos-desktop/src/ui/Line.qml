import QtQuick
import MaxOS

// One setting: icon, name and explanation on the left, the control on the right
Item {
    id: root
    property string icon
    property color tint: Theme.textDim // of the icon
    property string title
    property string note
    property bool last: false
    property bool link: false
    property bool usable: true
    opacity: usable ? 1 : 0.5
    property int controlWidth: 0
    default property alias control: slot.data
    // A switch on the right is worked by the whole line, which is easier to hit with a finger
    readonly property Item flips: {
        for (const c of slot.children)
            if (c instanceof Toggle)
                return c
        return null
    }
    signal clicked()
    width: parent ? parent.width : 400
    implicitHeight: Math.max(note === "" ? 52 : 62, texts.implicitHeight + 24, slot.implicitHeight + 18)
    Rectangle {
        anchors { fill: parent; margins: 3 }
        radius: Math.max(0, Theme.radius - 4)
        color: Theme.cardHover
        visible: root.link && area.containsMouse
    }
    MouseArea {
        id: area
        anchors.fill: parent
        enabled: root.link || (root.usable && root.flips !== null && root.flips.enabled)
        hoverEnabled: root.link
        onClicked: root.link ? root.clicked() : root.flips.clicked()
    }
    Icon {
        id: mark
        visible: root.icon !== ""
        anchors { left: parent.left; leftMargin: 18; verticalCenter: parent.verticalCenter }
        name: root.icon
        size: 21
        color: root.tint
    }
    Column {
        id: texts
        anchors { left: mark.visible ? mark.right : parent.left; leftMargin: mark.visible ? 16 : 18; right: slot.left; rightMargin: 16; verticalCenter: parent.verticalCenter }
        spacing: 3
        Txt { width: parent.width; text: root.title; font.weight: Font.Medium }
        Txt { width: parent.width; visible: root.note !== ""; text: root.note; dim: true; px: Theme.fontSize - 1; wrapMode: Text.WordWrap; elide: Text.ElideNone }
    }
    Row {
        id: slot
        enabled: root.usable
        anchors { right: parent.right; rightMargin: root.link ? 40 : 18; verticalCenter: parent.verticalCenter }
        spacing: 8
    }
    Icon {
        visible: root.link
        anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter }
        name: "ui:chevron-right"
        size: 17
        color: Theme.textFaint
    }
    Rectangle {
        visible: !root.last && root.parent !== null && root.y + root.height < root.parent.height - 2
        anchors { bottom: parent.bottom; left: parent.left; right: parent.right; leftMargin: 18; rightMargin: 18 }
        height: 1
        color: Theme.line
        opacity: 0.6
    }
}
