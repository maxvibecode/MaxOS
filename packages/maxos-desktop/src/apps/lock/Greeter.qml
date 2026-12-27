import QtQuick
import MaxOS

// The sign-in screen: who is it, and the password
Item {
    id: root
    readonly property var people: People.list
    // Beside running sessions, most likely somebody comes who isn't signed in yet
    property var who: people.find(p => p.name === Prefs.get("greeter.last", "") && !(Session.extra() && Session.signedIn[p.name]))
        ?? (Session.extra() ? people.find(p => !Session.signedIn[p.name]) : null) ?? people[0] ?? ({ name: "", fullName: "" })
    readonly property string running: Session.signedIn[who.name] ?? "" // the session of this person; it has a lock screen of its own
    Timer { id: over; interval: 1500; onTriggered: Qt.quit() }
    property string message
    SignIn {
        id: signIn
        onAccepted: Qt.quit() // greetd waits for this program to end before it starts the desktop
        onRefused: text => { root.message = text || qsTr("That is not the right password"); root.wrong() }
    }
    signal wrong()
    Instantiator {
        model: Screens.list
        Panel {
            id: window
            required property var modelData
            required property int index
            display: modelData
            shown: true
            layer: Panel.Bottom
            scope: "maxos-greeter"
            reserve: -1
            keyboard: index === 0 ? Panel.AllKeys : Panel.NoKeys
            appear: Panel.Plain
            edges: Panel.TopEdge | Panel.BottomEdge | Panel.LeftEdge | Panel.RightEdge
            width: display.size.width
            height: display.size.height
            color: Theme.solid
            LockView {
                id: view
                anchors.fill: parent
                main: window.index === 0
                button: root.running ? qsTr("Back to the desktop") : qsTr("Sign in")
                needsPassword: !root.running
                userName: root.who.name
                fullName: root.who.fullName
                picture: root.who.picture ?? ""
                busy: signIn.busy
                message: root.message
                onSubmit: text => {
                    root.message = ""
                    Prefs.set("greeter.last", root.who.name)
                    if (root.running) {
                        Session.activate(root.running)
                        if (Session.extra())
                            over.start()
                        return
                    }
                    signIn.start(root.who.name, text, ["/usr/bin/maxos-session"])
                }
                Connections { target: root; function onWrong() { view.shake() } }
                Column {
                    visible: view.main && root.people.length > 1
                    anchors { left: parent.left; bottom: parent.bottom; margins: 24 }
                    spacing: 6
                    Repeater {
                        model: root.people
                        Tap {
                            id: person
                            required property var modelData
                            readonly property bool on: root.who.name === modelData.name
                            width: 230
                            height: 52
                            label: modelData.fullName || modelData.name
                            ringRadius: Theme.radius
                            onClicked: { root.who = modelData; root.message = ""; view.clear() }
                            Rectangle { anchors.fill: parent; radius: Theme.radius; color: person.on ? "#33ffffff" : person.hovered ? "#24ffffff" : "transparent" }
                            Avatar { id: face; x: 9; anchors.verticalCenter: parent.verticalCenter; size: 34; picture: person.modelData.picture ?? ""; name: person.label }
                            Txt { anchors { left: face.right; leftMargin: 12; right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter } anchors.verticalCenterOffset: there.visible ? -9 : 0; text: person.label; color: "#ffffff"; font.weight: Font.Medium }
                            Txt { id: there; visible: !!Session.signedIn[person.modelData.name]; anchors { left: face.right; leftMargin: 12; verticalCenter: parent.verticalCenter; verticalCenterOffset: 10 } text: qsTr("Signed in"); color: view.faint; px: Theme.fontSize - 2 }
                        }
                    }
                }
            }
        }
    }
}
