import QtQuick
import MaxOS

// "Allow this change?": asks for a password when something needs administrator rights
Panel {
    id: root
    shown: AuthAgent.active
    display: Ctl.screen
    layer: Panel.Overlay
    scope: "maxos-auth"
    reserve: -1
    keyboard: Panel.AllKeys
    appear: Panel.Fade
    edges: Panel.TopEdge | Panel.BottomEdge | Panel.LeftEdge | Panel.RightEdge
    width: display.size.width
    height: display.size.height
    onShownChanged: if (shown) { Ctl.close(); field.text = ""; more.open = false; field.input.forceActiveFocus() }
    Connections {
        target: AuthAgent
        function onChanged() { if (AuthAgent.active && !AuthAgent.busy) { field.text = ""; field.input.forceActiveFocus() } }
    }
    Rectangle { anchors.fill: parent; color: Qt.rgba(0, 0, 0, 0.5) }
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }
    Glass {
        anchors.centerIn: parent
        width: 450
        height: body.implicitHeight + 52
        radius: Theme.radius + 4
        shadow: Theme.shadow
        strength: Theme.blur
        Sheet { anchors.fill: parent; radius: parent.radius; dense: true }
        FocusScope {
            anchors.fill: parent
            focus: true
            Keys.onEscapePressed: AuthAgent.cancel()
            Column {
                id: body
                x: 26
                y: 26
                width: parent.width - 52
                spacing: 16
                Row {
                    width: parent.width
                    spacing: 14
                    Icon { name: "ui:shield"; size: 34; color: Theme.accent; anchors.verticalCenter: parent.verticalCenter }
                    Txt { text: qsTr("Do you want to allow this?"); px: Theme.fontSize + 6; strong: true; anchors.verticalCenter: parent.verticalCenter }
                }
                Txt { width: parent.width; text: AuthAgent.message; wrapMode: Text.WordWrap; elide: Text.ElideNone; lineHeight: 1.2 }
                Row {
                    width: parent.width
                    spacing: 12
                    readonly property var who: People.list.find(p => p.name === AuthAgent.user) ?? ({ name: AuthAgent.user, fullName: AuthAgent.user, picture: "" })
                    Avatar { id: face; size: 44; picture: parent.who.picture ?? ""; name: parent.who.fullName || AuthAgent.user }
                    Column {
                        width: parent.width - 56
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 2
                        Txt { text: face.name; strong: true }
                        Txt { dim: true; px: Theme.fontSize - 1; text: AuthAgent.users.length > 1 ? qsTr("Administrator") : qsTr("Your sign-in password is needed") }
                    }
                }
                Flow {
                    width: parent.width
                    spacing: 7
                    visible: AuthAgent.users.length > 1
                    Repeater {
                        model: AuthAgent.users
                        Btn { required property string modelData; text: modelData; checked: AuthAgent.user === modelData; onClicked: AuthAgent.user = modelData }
                    }
                }
                Field {
                    id: field
                    width: parent.width
                    secret: !AuthAgent.visibleAnswer
                    hint: /^password:?$/i.test(AuthAgent.prompt.trim()) || AuthAgent.prompt === "" ? qsTr("Password") : AuthAgent.prompt
                    bad: AuthAgent.error !== ""
                    onAccepted: AuthAgent.answer(text)
                }
                Txt { width: parent.width; visible: text !== ""; text: AuthAgent.error; color: Theme.danger; wrapMode: Text.WordWrap; elide: Text.ElideNone }
                Column {
                    id: more
                    property bool open: false
                    width: parent.width
                    spacing: 6
                    Tap {
                        id: opener
                        width: words.width + 24
                        height: 24
                        label: words.text
                        onClicked: more.open = !more.open
                        Icon { name: more.open ? "ui:chevron-up" : "ui:chevron-down"; size: 14; color: Theme.textDim; anchors.verticalCenter: parent.verticalCenter }
                        Txt { id: words; x: 20; text: qsTr("Details"); dim: true; px: Theme.fontSize - 1; anchors.verticalCenter: parent.verticalCenter }
                    }
                    Txt { visible: more.open && AuthAgent.program !== ""; width: parent.width; text: qsTr("Program: %1").arg(AuthAgent.program); dim: true; px: Theme.fontSize - 1; wrapMode: Text.WrapAnywhere; elide: Text.ElideNone }
                    Txt { visible: more.open; width: parent.width; text: qsTr("Action: %1").arg(AuthAgent.action); dim: true; px: Theme.fontSize - 1; wrapMode: Text.WrapAnywhere; elide: Text.ElideNone }
                }
                Row {
                    anchors.right: parent.right
                    spacing: 10
                    Btn { text: qsTr("Cancel"); onClicked: AuthAgent.cancel() }
                    Btn { kind: "primary"; text: qsTr("Allow"); busy: AuthAgent.busy; onClicked: AuthAgent.answer(field.text) }
                }
            }
        }
    }
}
