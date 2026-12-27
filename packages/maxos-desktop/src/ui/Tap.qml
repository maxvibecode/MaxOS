import QtQuick
import MaxOS

// Anything that can be clicked: with the mouse, a finger or the keyboard
Item {
    id: root
    property alias hovered: area.containsMouse
    property alias pressed: area.pressed
    property alias buttons: area.acceptedButtons
    property alias cursor: area.cursorShape
    property alias area: area
    property bool focusable: true
    property string label
    property string tip
    property int ringRadius: Theme.radiusM
    signal clicked()
    signal rightClicked()
    signal middleClicked()
    signal doubleClicked()
    // Dragging, for things that can be moved. A DragHandler would swallow the plain clicks.
    property bool movable: false
    property bool moving: false
    signal moved(real x, real y)
    signal dropped(real x, real y)

    activeFocusOnTab: focusable && enabled
    Accessible.role: Accessible.Button
    Accessible.name: label
    Accessible.onPressAction: root.clicked()
    Keys.enabled: focusable // a list gives its first row the keyboard without being asked
    Keys.onReturnPressed: root.clicked()
    Keys.onEnterPressed: root.clicked()
    Keys.onSpacePressed: root.clicked()
    Keys.onMenuPressed: root.rightClicked()

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton
        preventStealing: root.movable
        property point from
        property bool dragged: false
        onPressed: mouse => { from = Qt.point(mouse.x, mouse.y); dragged = false }
        onPositionChanged: mouse => {
            if (!root.movable || !(mouse.buttons & Qt.LeftButton))
                return
            if (!dragged && Math.hypot(mouse.x - from.x, mouse.y - from.y) > 9)
                dragged = root.moving = true
            const p = mapToItem(root, mouse.x, mouse.y)
            if (root.moving)
                root.moved(p.x, p.y)
        }
        onReleased: mouse => {
            if (!root.moving)
                return
            const p = mapToItem(root, mouse.x, mouse.y)
            root.moving = false
            root.dropped(p.x, p.y)
        }
        onCanceled: root.moving = false
        onClicked: mouse => dragged ? undefined : mouse.button === Qt.RightButton ? root.rightClicked()
            : mouse.button === Qt.MiddleButton ? root.middleClicked() : root.clicked()
        onDoubleClicked: mouse => { if (mouse.button === Qt.LeftButton) root.doubleClicked() }
    }
    Rectangle {
        anchors { fill: parent; margins: -2 }
        z: 10
        visible: root.activeFocus && root.focusReason !== Qt.MouseFocusReason && root.focusReason !== Qt.OtherFocusReason && root.focusReason !== Qt.PopupFocusReason
        color: "transparent"
        radius: root.ringRadius + 2
        border { width: 2; color: Theme.accent }
    }
    property int focusReason: Qt.OtherFocusReason
    onActiveFocusChanged: if (activeFocus) focusReason = KeyWatch.keyboard ? Qt.TabFocusReason : Qt.MouseFocusReason
    Tip { text: root.tip; shown: root.hovered && root.tip !== "" && !root.pressed }
}
