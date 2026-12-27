import QtQuick
import MaxOS

// A scrolling area with a slim bar that appears while it is used
Flickable {
    id: root
    default property alias content: holder.data
    property int pad: 0
    property int spacing: 0
    contentWidth: width
    contentHeight: holder.implicitHeight + pad * 2
    boundsBehavior: Flickable.StopAtBounds
    clip: true
    flickDeceleration: 5000
    pixelAligned: true
    Column {
        id: holder
        x: root.pad
        y: root.pad
        width: root.width - root.pad * 2
        spacing: root.spacing
    }
    // Page Up, Page Down, Home and End, for a window that hands on its keys
    function byKey(event) {
        const most = Math.max(0, contentHeight - height)
        const to = event.key === Qt.Key_PageDown ? contentY + height * 0.9 : event.key === Qt.Key_PageUp ? contentY - height * 0.9
                 : event.key === Qt.Key_Home ? 0 : event.key === Qt.Key_End ? most : NaN
        if (isNaN(to) || most === 0)
            return
        glide.to = Math.max(0, Math.min(most, to))
        glide.restart()
        event.accepted = true
    }
    NumberAnimation { id: glide; target: root; property: "contentY"; duration: Theme.ms(180); easing.type: Easing.OutCubic }
    Wheel { view: root }
    ScrollMark { parent: root; view: root }
}
