import QtQuick
import MaxOS

// Full-screen choice behind Ctrl+Alt+Del and the power key
Panel {
    id: root
    shown: Ctl.open === "power"
    display: Ctl.screen
    layer: Panel.Overlay
    scope: "maxos-power"
    reserve: -1
    keyboard: Panel.AllKeys
    appear: Panel.Fade
    edges: Panel.TopEdge | Panel.BottomEdge | Panel.LeftEdge | Panel.RightEdge
    width: display.size.width
    height: display.size.height
    onShownChanged: if (shown) first.forceActiveFocus(Qt.TabFocusReason)
    component Big: Tap {
        id: big
        property string icon
        property string text
        width: 124
        height: 124
        label: text
        ringRadius: Theme.radius + 4
        Keys.onRightPressed: nextItemInFocusChain(true).forceActiveFocus(Qt.TabFocusReason)
        Keys.onLeftPressed: nextItemInFocusChain(false).forceActiveFocus(Qt.TabFocusReason)
        Rectangle { anchors.fill: parent; radius: Theme.radius + 4; color: big.pressed ? Theme.cardPressed : big.hovered || big.activeFocus ? Theme.cardHover : Theme.card; border { width: 1; color: Theme.line } }
        Icon { anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 32 } name: big.icon; size: 32; color: Theme.text }
        Txt { anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 22 } text: big.text; font.weight: Font.Medium }
    }
    Glass {
        anchors.fill: parent
        strength: Theme.blur
        Rectangle { anchors.fill: parent; color: Theme.alpha(Theme.solid, Theme.effects ? 0.62 : 0.97) }
        MouseArea { anchors.fill: parent; onClicked: Ctl.close() }
        FocusScope {
            anchors.fill: parent
            focus: true
            Keys.onEscapePressed: Ctl.close()
            Column {
                anchors.centerIn: parent
                spacing: 32
                Column {
                    anchors.horizontalCenter: parent.horizontalCenter
                    spacing: 12
                    Avatar { anchors.horizontalCenter: parent.horizontalCenter; size: 76 }
                    Txt { anchors.horizontalCenter: parent.horizontalCenter; text: Session.fullName; px: Theme.fontSize + 7; strong: true }
                }
                Row {
                    spacing: 14
                    Big { id: first; icon: "ui:lock"; text: qsTr("Lock"); onClicked: { Ctl.close(); Session.lock() } }
                    Big { visible: People.list.length > 1 && !Session.live; icon: "ui:users"; text: qsTr("Switch user"); onClicked: { Ctl.close(); Session.switchPerson() } }
                    Big { icon: "ui:logout"; text: qsTr("Sign out"); onClicked: { Ctl.close(); Session.logOut() } }
                    Big { visible: Session.canSuspend; icon: "ui:sleep"; text: qsTr("Sleep"); onClicked: { Ctl.close(); Session.suspend() } }
                    Big { icon: "ui:restart"; text: Updates.ready ? qsTr("Update and restart") : qsTr("Restart"); onClicked: { Ctl.close(); Session.restart() } }
                    Big { icon: "ui:power"; text: qsTr("Shut down"); onClicked: { Ctl.close(); Session.shutDown() } }
                    Big { icon: "ui:activity"; text: qsTr("Task Manager"); onClicked: { Ctl.close(); Apps.launch("org.maxos.TaskManager") } }
                }
                Btn { anchors.horizontalCenter: parent.horizontalCenter; text: qsTr("Cancel"); width: 124; onClicked: Ctl.close() }
            }
        }
    }
}
