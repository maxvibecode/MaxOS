import QtQuick
import MaxOS

// Smooth wheel scrolling for a list or scrolling area
WheelHandler {
    id: root
    required property Flickable view
    property real goal: 0
    acceptedDevices: PointerDevice.Mouse
    target: null
    onWheel: event => {
        if (view.contentHeight <= view.height)
            return
        const start = view.originY ?? 0
        const from = motion.running ? goal : view.contentY
        goal = Math.max(start, Math.min(start + view.contentHeight - view.height, from - event.angleDelta.y * 0.9))
        if (Theme.ms(100) === 0) {
            view.contentY = goal
            return
        }
        motion.stop()
        motion.from = view.contentY
        motion.to = goal
        motion.start()
    }
    property NumberAnimation motion: NumberAnimation {
        target: root.view
        property: "contentY"
        duration: Theme.ms(180)
        easing.type: Easing.OutCubic
    }
}
