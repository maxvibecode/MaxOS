import QtQuick
import MaxOS

// What others in the network can use of this computer
SetPage {
    id: root
    title: qsTr("Sharing")
    note: qsTr("What others in your network can use of this computer. It is all off until you switch it on.")
    property var now: ({ host: "", address: "", folders: false, shares: [], terminal: false })
    property string folder // the one that is about to be shared
    function name(path) { return path.split("/").filter(p => p !== "").pop() ?? "" }
    function choose(path) {
        folder = path
        title_.text = name(path)
        change.on = false
        word.text = ""
        add.open()
        word.take()
    }
    Connections { target: Setup; function onShown(page) { root.look() } }
    function look() {
        if (Setup.page === "sharing" && Setup.part.startsWith("/")) { // from the menu of a folder in Files
            const path = Setup.part
            Setup.part = ""
            choose(path)
        }
    }
    Component.onCompleted: look()

    SetGroup {
        title: qsTr("Folders")
        note: qsTr("Windows, Mac and Linux computers see them. To open one, people sign in with your user name and your password.")
        SetSwitch { visible: root.now.shares.length > 0; height: visible ? implicitHeight : 0; icon: "ui:folder"; title: qsTr("Shared folders"); note: root.now.folders ? qsTr("Others can open them while this computer is on") : qsTr("Off. Nobody can open them at the moment"); on: root.now.folders; onToggled: v => act.run(["sharing", "folders", v ? "on" : "off"]) }
        Repeater {
            model: Rows { key: "name"; list: root.now.shares }
            Line {
                id: row
                required property var modelData
                readonly property string address: "\\\\" + root.now.host + "\\" + modelData.name
                icon: modelData.write ? "ui:edit" : "ui:eye"
                title: modelData.name
                note: modelData.path + "  ·  " + (modelData.write ? qsTr("others can change files") : qsTr("others can only look"))
                Btn { kind: "subtle"; icon: "ui:copy"; tip: qsTr("Copy the address for Windows: %1").arg(row.address); onClicked: Clipboard.put(row.address) }
                Btn { text: qsTr("Stop sharing"); enabled: !act.running; onClicked: act.run(["sharing", "remove", row.modelData.name]) }
            }
        }
        Line { icon: "ui:plus"; title: qsTr("Share a folder"); note: qsTr("Or right-click it in Files"); Btn { text: qsTr("Choose…"); busy: act.running; onClicked: pick.open() } }
    }
    SetGroup {
        title: qsTr("From another computer")
        SetSwitch { icon: "ui:terminal"; title: qsTr("Remote terminal (SSH)"); note: qsTr("People with an account on this computer can sign in and type commands"); on: root.now.terminal; onToggled: v => act.run(["remote-terminal", v ? "on" : "off"]) }
        Line {
            id: ssh
            readonly property string command: "ssh " + Session.userName + "@" + (root.now.address || root.now.host)
            visible: root.now.terminal
            height: visible ? implicitHeight : 0
            icon: "ui:tag"
            title: ssh.command
            note: qsTr("Type this on the other computer. It works in the Windows terminal as well")
            Btn { kind: "subtle"; icon: "ui:copy"; tip: qsTr("Copy"); onClicked: Clipboard.put(ssh.command) }
        }
    }
    SetGroup {
        title: qsTr("This computer in the network")
        Line { icon: "ui:monitor"; title: qsTr("Name"); implicitHeight: 46; Txt { anchors.verticalCenter: parent.verticalCenter; dim: true; text: root.now.host } Btn { text: qsTr("Change"); onClicked: Setup.go("about") } }
        Line { visible: root.now.address !== ""; height: visible ? implicitHeight : 0; icon: "ui:globe"; title: qsTr("Address"); implicitHeight: 46; Txt { anchors.verticalCenter: parent.verticalCenter; dim: true; text: root.now.address } Btn { kind: "subtle"; icon: "ui:copy"; tip: qsTr("Copy"); onClicked: Clipboard.put(root.now.address) } }
    }

    FilePicker { id: pick; pickFolder: true; title: qsTr("Choose a folder to share"); acceptText: qsTr("Choose"); onPicked: file => root.choose(file) }
    Job { id: ask; auto: true; command: ["maxos-sharing", "--json"]; onFinished: (code, output) => { try { root.now = JSON.parse(output) } catch (e) {} } }
    Job {
        id: act
        admin: true
        property bool adding: false
        onFinished: (code, output, error) => {
            ask.run()
            const mine = adding
            adding = false
            if (code === 126) { // the question for the password was closed
                add.busy = false
            } else if (mine) {
                add.busy = false
                if (code === 0)
                    add.close()
                else
                    add.error = error.trim() || qsTr("That did not work.")
            } else if (code !== 0) {
                bad.text = error.trim() || output
                bad.open()
            }
        }
    }
    Ask {
        id: add
        icon: "ui:folder"
        title: qsTr("Share “%1”").arg(root.name(root.folder))
        text: qsTr("Others open it with your user name, %1, and the password you use to sign in.").arg(Session.userName)
        accept: qsTr("Share")
        stays: true
        ready: title_.text.trim() !== "" && word.text !== ""
        onAccepted: {
            busy = true
            error = ""
            act.adding = true
            act.run(["sharing", "add", root.folder, title_.text.trim(), ...(change.on ? ["--write"] : [])], word.text + "\n")
            word.text = ""
        }
        Field { id: title_; width: parent.width; icon: "ui:tag"; hint: qsTr("Name in the network"); onAccepted: word.take() }
        Field { id: word; width: parent.width; icon: "ui:lock"; hint: qsTr("Your password"); secret: true; onAccepted: add.agree() }
        Row {
            spacing: 12
            Toggle { id: change; label: may.text; onToggled: v => on = v }
            Txt { id: may; anchors.verticalCenter: parent.verticalCenter; text: qsTr("Others can also change and delete files"); TapHandler { onTapped: change.toggled(!change.on) } }
        }
    }
    Ask { id: bad; icon: "ui:warning"; title: qsTr("This did not work"); cancel: "" }
}
