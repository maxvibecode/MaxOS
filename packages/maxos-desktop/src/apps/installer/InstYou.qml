import QtQuick
import MaxOS

InstPage {
    id: root
    title: qsTr("Who uses this computer?")
    note: qsTr("You can add more people later.")
    property bool touched: InstallPlan.user !== "" && InstallPlan.user !== People.shortName(InstallPlan.full)
    readonly property bool goodName: /^[a-z_][a-z0-9_-]{0,31}$/.test(name.text)
    readonly property bool goodComputer: /^[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?$/.test(computer.text)
    readonly property bool same: password.text === again.text
    ready: goodName && goodComputer && password.text !== "" && same
    hint: name.text !== "" && !goodName ? qsTr("The user name has small letters, digits, - and _, and starts with a letter.")
        : !goodComputer ? qsTr("The computer's name can have letters, digits and - only.")
        : again.text !== "" && !same ? qsTr("The two passwords are different.")
        : password.text !== "" && password.text.length < 6 ? qsTr("A longer password is safer. Six characters or more are better.") : ""
    function leave() {
        InstallPlan.full = full.text.trim()
        InstallPlan.user = name.text
        InstallPlan.password = same ? password.text : ""
        InstallPlan.computer = computer.text
    }
    component Entry: Item {
        id: entry
        property string title
        property string note
        default property alias control: slot.data
        width: parent.width
        height: Math.max(48, slot.height)
        Column {
            anchors.verticalCenter: parent.verticalCenter
            width: 200
            spacing: 2
            Txt { width: parent.width; text: entry.title; font.weight: Font.Medium }
            Txt { width: parent.width; visible: entry.note !== ""; text: entry.note; dim: true; px: Theme.fontSize - 2; wrapMode: Text.WordWrap; elide: Text.ElideNone }
        }
        Item { id: slot; anchors { left: parent.left; leftMargin: 216; right: parent.right; verticalCenter: parent.verticalCenter } height: childrenRect.height }
    }
    Column {
        width: parent.width
        spacing: 8
        Entry { title: qsTr("Your name"); Field { id: full; width: Math.min(parent.width, 420); hint: qsTr("For example Alex Kim"); text: InstallPlan.full; onEdited: t => { if (!root.touched) name.text = People.shortName(t) } onAccepted: name.take() } }
        Entry { title: qsTr("User name"); note: qsTr("For signing in and your folder"); Field { id: name; width: Math.min(parent.width, 420); text: InstallPlan.user; bad: text !== "" && !root.goodName; onEdited: root.touched = true; onAccepted: password.take() } }
        Entry { title: qsTr("Password"); Field { id: password; width: Math.min(parent.width, 420); secret: true; text: InstallPlan.password; onAccepted: again.take() } }
        Entry { title: qsTr("Password again"); Field { id: again; width: Math.min(parent.width, 420); secret: true; text: InstallPlan.password; bad: text !== "" && !root.same; onAccepted: computer.take() } }
        Entry { title: qsTr("Name of the computer"); note: qsTr("How others see it on the network"); Field { id: computer; width: Math.min(parent.width, 420); text: InstallPlan.computer; bad: !root.goodComputer; onAccepted: root.done() } }
        Entry { title: qsTr("Time zone"); Choice { width: Math.min(parent.width, 420); options: Region.timezones(); value: InstallPlan.timezone; onChosen: v => InstallPlan.timezone = v } }
        Entry { title: qsTr("Sign in by itself"); note: qsTr("Without asking for the password"); Toggle { label: qsTr("Sign in by itself"); on: InstallPlan.autologin; onToggled: v => InstallPlan.autologin = v } }
    }
    signal done()
    function begin() { full.take() }
}
