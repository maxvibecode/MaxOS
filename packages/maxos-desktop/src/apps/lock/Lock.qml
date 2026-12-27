import QtQuick
import MaxOS

// The lock screen. It ends when the password was right.
Item {
    id: root
    property bool going: false
    property string message
    signal wrong()
    Component.onCompleted: {
        if (Locker.lock()) {
            going = true
            if (startArguments.includes("--switch"))
                leave.start()
        }
        else
            Qt.exit(3)
    }
    // Not before the lock screen covers everything
    Timer { id: leave; interval: 350; onTriggered: Session.showSignIn() }
    Connections {
        target: Locker
        function onRefused() { Qt.exit(0) }
    }
    Password {
        id: password
        onAccepted: { Locker.unlock(); Qt.quit() }
        onRefused: text => { root.message = text || qsTr("That is not the right password"); root.wrong() }
    }
    Instantiator {
        model: root.going ? Screens.list : []
        LockWindow {
            id: window
            required property var modelData
            required property int index
            display: modelData
            color: Theme.solid
            LockView {
                id: view
                anchors.fill: parent
                main: window.index === 0
                messages: Waiting.list
                userName: Session.userName
                fullName: Session.fullName
                picture: Session.picture
                busy: password.busy
                message: root.message
                onSubmit: text => { root.message = ""; password.check(text) }
                Tap {
                    id: others
                    visible: view.main && People.list.length > 1 && !Session.live
                    anchors { left: parent.left; bottom: parent.bottom; margins: 24 }
                    width: otherWords.implicitWidth + 62
                    height: 42
                    ringRadius: 21
                    label: qsTr("Switch user")
                    onClicked: Session.showSignIn()
                    Rectangle { anchors.fill: parent; radius: 21; color: others.pressed ? "#40ffffff" : others.hovered || others.activeFocus ? "#30ffffff" : "#1affffff" }
                    Icon { x: 16; anchors.verticalCenter: parent.verticalCenter; name: "ui:users"; size: 20; color: view.ink }
                    Txt { id: otherWords; x: 46; anchors.verticalCenter: parent.verticalCenter; text: others.label; color: view.ink }
                }
                Connections { target: root; function onWrong() { view.shake() } }
            }
        }
    }
}
