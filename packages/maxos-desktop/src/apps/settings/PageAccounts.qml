import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Accounts")
    readonly property var me: People.list.find(p => p.me) ?? { name: Session.userName, fullName: Session.fullName, admin: true, picture: "" }
    property string automatic
    SetGroup {
        Item {
            width: parent.width
            height: 116
            Avatar { id: face; x: 22; anchors.verticalCenter: parent.verticalCenter; size: 76; picture: root.me.picture; name: root.me.fullName }
            Column {
                anchors { left: face.right; leftMargin: 22; right: change.left; rightMargin: 16; verticalCenter: parent.verticalCenter }
                spacing: 3
                Txt { width: parent.width; text: root.me.fullName; px: Theme.fontSize + 7; strong: true }
                Txt { width: parent.width; dim: true; text: root.me.name + "  ·  " + (root.me.admin ? qsTr("Can change the system") : qsTr("Standard account")) }
            }
            Btn { id: change; anchors { right: parent.right; rightMargin: 20; verticalCenter: parent.verticalCenter } text: qsTr("Change picture"); onClicked: { pick.user = root.me.name; pick.open() } }
        }
        Line { icon: "ui:user"; title: qsTr("Your name"); Field { id: full; width: 230; text: root.me.fullName; anchors.verticalCenter: parent.verticalCenter; onAccepted: act.run(["user-name", root.me.name, text]) } Btn { text: qsTr("Save"); enabled: full.text !== "" && full.text !== root.me.fullName; onClicked: act.run(["user-name", root.me.name, full.text]) } }
        Line { icon: "ui:key"; title: qsTr("Password"); note: Session.live ? qsTr("Not used while you try MaxOS from the flash drive") : ""; Btn { text: qsTr("Change…"); enabled: !Session.live; onClicked: { old.text = ""; one.text = ""; two.text = ""; secret.open(); old.take() } } }
        SetSwitch { icon: "ui:unlock"; title: qsTr("Sign in without a password when the computer starts"); note: qsTr("Anyone who switches it on can use your files"); usable: !Session.live; on: root.automatic === root.me.name; onToggled: v => { root.automatic = v ? root.me.name : ""; act.run(["autologin", v ? root.me.name : ""]) } }
        SetLink { page: "power"; icon: "ui:lock"; title: qsTr("Lock the screen after a break") }
    }
    SetGroup {
        title: qsTr("Other people")
        note: qsTr("Everyone has their own files, apps and look.")
        Repeater {
            model: People.list.filter(p => !p.me)
            Item {
                id: row
                required property var modelData
                width: parent.width
                height: 64
                Avatar { id: small; x: 16; anchors.verticalCenter: parent.verticalCenter; size: 38; picture: row.modelData.picture; name: row.modelData.fullName }
                Column {
                    anchors { left: small.right; leftMargin: 15; right: tools.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                    Txt { width: parent.width; text: row.modelData.fullName; font.weight: Font.Medium }
                    Txt { width: parent.width; dim: true; px: Theme.fontSize - 1; text: row.modelData.name }
                }
                Row {
                    id: tools
                    anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter }
                    spacing: 8
                    Choice { width: 210; options: [{ value: true, text: qsTr("Can change the system") }, { value: false, text: qsTr("Standard account") }]; value: row.modelData.admin; onChosen: v => act.run(["user-admin", row.modelData.name, v ? "yes" : "no"]) }
                    Btn { kind: "subtle"; icon: "ui:key"; tip: qsTr("New password"); onClicked: { reset.user = row.modelData; fresh.text = ""; reset.open(); fresh.take() } }
                    Btn { kind: "subtle"; icon: "ui:trash"; tip: qsTr("Remove"); onClicked: { gone.user = row.modelData; files.on = false; gone.open() } }
                }
                Rectangle { anchors { bottom: parent.bottom; left: parent.left; right: parent.right; leftMargin: 18; rightMargin: 18 } height: 1; color: Theme.line; opacity: 0.6 }
            }
        }
        Line { icon: "ui:plus"; title: qsTr("Add someone"); Btn { text: qsTr("Add…"); enabled: !Session.live; onClicked: { who.text = ""; login.text = ""; pass.text = ""; once.text = ""; boss.on = false; add.open(); who.take() } } }
    }
    Component.onCompleted: ask.run()
    Job { id: ask; command: ["sh", "-c", ". /etc/maxos/session.conf 2>/dev/null; printf %s \"$AutologinUser\""]; onFinished: (code, output) => root.automatic = output }
    Job { id: act; admin: true; onFinished: (code, output, error) => { People.refresh(); Session.refresh(); ask.run(); if (code !== 0 && code !== 126) { bad.text = error || output; bad.open() } } }
    Job {
        id: words
        admin: true
        property var dialog: null
        onFinished: (code, output, error) => {
            dialog.busy = false
            People.refresh()
            if (code === 0)
                dialog.close()
            else
                dialog.error = error || output || qsTr("This did not work.")
        }
    }
    FilePicker { id: pick; property string user; title: qsTr("Choose a picture"); filters: [qsTr("Pictures") + "|*.jpg *.jpeg *.png *.webp"]; onPicked: file => { const p = People.squarePicture(file); if (p !== "") act.run(["user-picture", user, p]) } }
    Ask { id: bad; title: qsTr("This did not work"); cancel: "" }
    Ask {
        id: secret
        icon: "ui:key"
        title: qsTr("Change your password")
        text: SysInfo.encrypted ? qsTr("The password that unlocks the disk when the computer starts stays the same.") : ""
        accept: qsTr("Change")
        stays: true
        ready: one.text !== "" && one.text === two.text
        onAccepted: { busy = true; words.dialog = secret; words.run(["own-password", root.me.name], old.text + "\n" + one.text + "\n") }
        Field { id: old; width: parent.width; secret: true; hint: qsTr("Password now") }
        Field { id: one; width: parent.width; secret: true; hint: qsTr("New password") }
        Field { id: two; width: parent.width; secret: true; hint: qsTr("New password again"); bad: text !== "" && text !== one.text }
        Txt { visible: one.text !== "" && one.text.length < 8; width: parent.width; wrapMode: Text.WordWrap; elide: Text.ElideNone; dim: true; text: qsTr("Short passwords are easy to guess. Eight characters or more are better.") }
    }
    Ask {
        id: reset
        property var user: null
        icon: "ui:key"
        title: qsTr("New password for %1").arg(user?.fullName ?? "")
        accept: qsTr("Set password")
        stays: true
        ready: fresh.text !== ""
        onAccepted: { busy = true; words.dialog = reset; words.run(["user-password", user.name], fresh.text + "\n") }
        Field { id: fresh; width: parent.width; secret: true; hint: qsTr("New password") }
    }
    Ask {
        id: add
        icon: "ui:user"
        title: qsTr("Add someone")
        accept: qsTr("Add")
        stays: true
        ready: who.text !== "" && login.text !== "" && pass.text !== "" && pass.text === once.text
        onAccepted: { busy = true; words.dialog = add; words.run(["user-add", login.text, who.text, boss.on ? "admin" : "standard"], pass.text + "\n") }
        Field { id: who; width: parent.width; hint: qsTr("Name"); onEdited: t => login.text = People.shortName(t) }
        Field { id: login; width: parent.width; hint: qsTr("Short name for signing in") }
        Field { id: pass; width: parent.width; secret: true; hint: qsTr("Password"); onAccepted: once.take() }
        Field { id: once; width: parent.width; secret: true; hint: qsTr("Password again"); bad: text !== "" && text !== pass.text }
        Item { width: parent.width; height: 30; Txt { id: bossText; anchors.verticalCenter: parent.verticalCenter; text: qsTr("May change the system and install apps"); TapHandler { onTapped: boss.toggled(!boss.on) } } Toggle { id: boss; label: bossText.text; anchors { right: parent.right; verticalCenter: parent.verticalCenter } onToggled: v => on = v } }
    }
    Ask {
        id: gone
        property var user: null
        icon: "ui:trash"
        danger: true
        stays: true
        title: qsTr("Remove %1?").arg(user?.fullName ?? "")
        text: files.on ? qsTr("The account and the folder /home/%1 with everything in it are deleted. This cannot be undone.").arg(user?.name ?? "") : qsTr("The account is removed. The folder /home/%1 stays on the disk.").arg(user?.name ?? "")
        accept: qsTr("Remove")
        onAccepted: { busy = true; words.dialog = gone; words.run(["user-remove", user.name, files.on ? "delete" : "keep"]) }
        Item { width: parent.width; height: 30; Txt { id: filesText; anchors.verticalCenter: parent.verticalCenter; text: qsTr("Delete their files as well"); TapHandler { onTapped: files.toggled(!files.on) } } Toggle { id: files; label: filesText.text; anchors { right: parent.right; verticalCenter: parent.verticalCenter } onToggled: v => on = v } }
    }
}
