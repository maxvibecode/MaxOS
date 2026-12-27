import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Privacy and security")
    property var wall: ({ on: true, open: [] })
    readonly property var answers: Consent.answers()
    readonly property var asked: ({
        camera: { icon: "ui:camera", text: qsTr("Use the camera") },
        microphone: { icon: "ui:mic", text: qsTr("Use the microphone") },
        screenshot: { icon: "ui:screenshot", text: qsTr("Take pictures of the screen") },
        background: { icon: "ui:apps", text: qsTr("Run in the background") },
        wallpaper: { icon: "ui:wallpaper", text: qsTr("Change the wallpaper") },
    })
    readonly property var services: [
        { id: "phone", title: qsTr("Phone link"), note: qsTr("KDE Connect on your phone") },
    ]
    SetGroup {
        Line { icon: SysInfo.encrypted ? "ui:lock" : "ui:unlock"; title: qsTr("Disk encryption"); note: SysInfo.encrypted ? qsTr("Your files cannot be read without the password, even if someone takes the disk out") : qsTr("Off. It can only be switched on while installing MaxOS"); Txt { anchors.verticalCenter: parent.verticalCenter; text: SysInfo.encrypted ? qsTr("On") : qsTr("Off"); color: SysInfo.encrypted ? Theme.good : Theme.textDim; strong: true } }
        Line { icon: "ui:shield-check"; title: qsTr("Secure Boot"); note: SysInfo.secureBoot ? qsTr("Only signed software can start before MaxOS") : SysInfo.firmware === "BIOS" ? qsTr("This computer starts in the older BIOS way, which does not have it") : qsTr("Can be switched on in the firmware of the computer. MaxOS works with it."); Txt { anchors.verticalCenter: parent.verticalCenter; text: SysInfo.secureBoot ? qsTr("On") : qsTr("Off"); color: SysInfo.secureBoot ? Theme.good : Theme.textDim; strong: true } }
        SetLink { page: "update"; icon: "ui:update"; title: qsTr("Updates"); note: qsTr("The most important protection") }
        SetLink { page: "power"; icon: "ui:lock"; title: qsTr("Screen lock") }
    }
    SetGroup {
        title: qsTr("Firewall")
        note: qsTr("Keeps others in the network from reaching this computer. What you start yourself still works.")
        SetSwitch { icon: "ui:shield"; title: qsTr("Firewall"); on: root.wall.on; onToggled: v => { root.wall = Object.assign({}, root.wall, { on: v }); v ? act.run(["firewall", "on"]) : off.open() } }
        SetLink { page: "sharing"; icon: "ui:folder"; title: qsTr("Sharing"); note: root.wall.open.includes("files") || root.wall.open.includes("ssh") ? qsTr("Others can use a part of this computer") : qsTr("Nothing of this computer is shared") }
        Repeater {
            model: root.services
            Line { id: row; required property var modelData; readonly property bool on: root.wall.open.includes(modelData.id); icon: on ? "ui:unlock" : "ui:lock"; title: modelData.title; note: modelData.note; Toggle { anchors.verticalCenter: parent.verticalCenter; label: row.title; on: row.on; onToggled: v => { root.wall = Object.assign({}, root.wall, { open: v ? root.wall.open.concat([row.modelData.id]) : root.wall.open.filter(s => s !== row.modelData.id) }); act.run(["firewall", v ? "open" : "close", row.modelData.id]) } } }
        }
    }
    SetGroup {
        visible: root.answers.length > 0
        title: qsTr("What programs may do")
        note: qsTr("They asked, and this is what you answered.")
        Repeater {
            model: root.answers
            Line {
                id: answer
                required property var modelData
                property bool on: modelData.on
                readonly property var app: Apps.info(modelData.app)
                icon: root.asked[modelData.id].icon
                title: app.name || modelData.app || qsTr("Programs outside a sandbox")
                note: root.asked[modelData.id].text
                Toggle { anchors.verticalCenter: parent.verticalCenter; label: answer.title; on: answer.on; onToggled: v => { answer.on = v; Consent.change(answer.modelData, v) } }
            }
        }
    }
    SetGroup {
        title: qsTr("What MaxOS remembers")
        SetSwitch { look: "start.recent"; def: true; icon: "ui:history"; title: qsTr("Files you opened lately") }
        SetSwitch { pref: "clipboard.history"; def: true; icon: "ui:clipboard"; title: qsTr("What you copied"); note: qsTr("Until you sign out. Passwords from password managers are never kept.") }
        Line { icon: "ui:trash"; title: qsTr("Forget all of it now"); Btn { text: qsTr("Clear"); onClicked: { Recents.clear(); Apps.run(["maxos-shell", "do", "forget"]) } } }
        Line { icon: "ui:eye-off"; title: qsTr("MaxOS sends nothing about you"); note: qsTr("There is no account, no advertising and no usage data. Only the update service is asked for new versions.") }
    }
    Ask { id: off; icon: "ui:warning"; danger: true; title: qsTr("Turn the firewall off?"); text: qsTr("Others in the same network, for example in a café, can then reach services on this computer."); accept: qsTr("Turn off"); onAccepted: act.run(["firewall", "off"]); onRejected: ask.run() }
    Job { id: ask; auto: true; command: ["maxos-firewall", "status", "--json"]; onFinished: (code, output) => { try { root.wall = JSON.parse(output) } catch (e) {} } }
    Job { id: act; admin: true; onFinished: ask.run() }
}
