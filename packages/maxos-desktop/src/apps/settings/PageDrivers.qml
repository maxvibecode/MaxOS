import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Drivers")
    note: qsTr("MaxOS finds the drivers for this computer by itself. This is what it uses.")
    property var all: ({ devices: [], offers: {}, computer: {}, code: null })
    property var offer: null
    property real part: -1
    property string step
    readonly property var marks: ({ good: "ui:check-circle", better: "ui:arrow-up", basic: "ui:info", missing: "ui:warning" })
    readonly property var icons: ({ graphics: "ui:gpu", wifi: "ui:wifi-4", network: "ui:wired", sound: "ui:speaker" })
    function read(output) { try { all = JSON.parse(output) } catch (e) {} }

    // The step that only the person at the screen can do
    SetGroup {
        visible: !!root.all.code
        Column {
            x: 24
            width: parent.width - 48
            topPadding: 22
            bottomPadding: 22
            spacing: 12
            Row {
                spacing: 14
                Icon { name: "ui:shield"; size: 28; color: Theme.accent; anchors.verticalCenter: parent.verticalCenter }
                Txt { text: qsTr("One step is left"); strong: true; px: Theme.fontSize + 5; anchors.verticalCenter: parent.verticalCenter }
            }
            Txt { width: parent.width; wrapMode: Text.WordWrap; elide: Text.ElideNone; lineHeight: 1.25; text: qsTr("Secure Boot protects this computer from changed drivers. That is why it asks you once whether it may trust the new one:") }
            Txt { width: parent.width; wrapMode: Text.WordWrap; elide: Text.ElideNone; lineHeight: 1.35; text: qsTr("1.  Restart. When a blue screen appears, press any key.\n2.  Choose “Enroll MOK”, then “Continue”, then “Yes”.\n3.  Type this code and press Enter. Nothing shows while you type.") }
            Rectangle {
                width: number.implicitWidth + 44
                height: 58
                radius: Theme.radiusM
                color: Theme.field
                border { width: 1; color: Theme.line }
                Txt { id: number; anchors.centerIn: parent; text: root.all.code ? root.all.code.slice(0, 4) + "  " + root.all.code.slice(4) : ""; font.family: Theme.monoFont; px: Theme.fontSize + 12; strong: true }
            }
            Txt { width: parent.width; wrapMode: Text.WordWrap; elide: Text.ElideNone; lineHeight: 1.25; dim: true; text: qsTr("4.  Choose “Reboot”. Write the code down or take a photo of it. If you miss the blue screen, nothing breaks: the built-in driver stays in use and you can do this later.") }
            Btn { kind: "primary"; icon: "ui:restart"; text: qsTr("Restart now"); onClicked: Session.restart() }
        }
    }
    SetGroup {
        visible: work.running
        Item {
            width: parent.width
            height: 96
            Txt { x: 24; y: 20; width: parent.width - 48; text: root.step || qsTr("Starting…"); strong: true }
            Txt { x: 24; y: 42; width: parent.width - 48; dim: true; px: Theme.fontSize - 1; text: qsTr("You can go on working. Please don't switch the computer off.") }
            Progress { anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 22 } part: root.part }
        }
    }
    SetGroup {
        Line { visible: look.running && root.all.devices.length === 0; height: visible ? implicitHeight : 0; icon: "ui:search"; title: qsTr("Looking at this computer…") }
        Repeater {
            model: root.all.devices
            Line {
                id: row
                required property var modelData
                icon: root.icons[modelData.kind] ?? "ui:cpu"
                title: modelData.name
                note: modelData.text
                Icon { anchors.verticalCenter: parent.verticalCenter; visible: !row.modelData.offer; name: root.marks[row.modelData.state]; size: 20; color: row.modelData.state === "good" ? Theme.good : row.modelData.state === "missing" ? Theme.warn : Theme.textDim }
                Btn { visible: !!row.modelData.offer; enabled: !work.running; kind: "primary"; text: qsTr("Install"); onClicked: { root.offer = Object.assign({ id: row.modelData.offer }, root.all.offers[row.modelData.offer]); ask.open() } }
                Btn { visible: ["nvidia", "wl"].includes(row.modelData.driver); enabled: !work.running; text: qsTr("Use the built-in one"); onClicked: { back.what = row.modelData.driver === "wl" ? "broadcom" : "nvidia"; back.open() } }
            }
        }
    }
    SetGroup {
        title: qsTr("This computer")
        Line { icon: "ui:cpu"; title: root.all.computer.name ?? qsTr("Processor"); note: root.all.computer.cores ? qsTr("%1 cores, %2 threads").arg(root.all.computer.cores).arg(root.all.computer.threads) : "" }
        Line { icon: "ui:memory"; title: qsTr("%1 GB of memory").arg(Math.round((root.all.computer.memory ?? 0) / 1024)) }
        Line { icon: "ui:shield-check"; title: root.all.computer.firmware === "bios" ? qsTr("Starts with BIOS") : root.all.computer.secure_boot ? qsTr("Starts with UEFI, Secure Boot is on") : qsTr("Starts with UEFI, Secure Boot is off"); note: root.all.computer.firmware !== "bios" && !root.all.computer.secure_boot ? qsTr("MaxOS works with Secure Boot. You can switch it on in the firmware settings.") : "" }
        SetLink { page: "performance"; icon: "ui:gauge"; title: qsTr("Performance profile"); note: { const n = { lite: qsTr("Lite"), balanced: qsTr("Balanced"), full: qsTr("Full") }; return qsTr("%1 fits this computer").arg(n[root.all.computer.profile] ?? "…") } }
        SetLink { page: "games"; icon: "ui:gamepad"; title: qsTr("Games"); note: qsTr("What this computer can run") }
    }
    Ask {
        id: ask
        icon: "ui:gpu"
        title: qsTr("Install %1?").arg(root.offer?.title ?? "")
        accept: qsTr("Install")
        text: qsTr("%1. About %2 MB.\n\nMaxOS makes a restore point first and builds the driver for this computer. That takes a few minutes.").arg(root.offer?.note ?? "").arg(root.offer?.download ?? 0)
        Btn { kind: "subtle"; icon: "ui:external"; text: qsTr("Read the licence"); onClicked: Apps.open(root.offer.link) }
        onAccepted: work.go("install", root.offer.id)
    }
    Ask {
        id: back
        property string what
        icon: "ui:undo"
        title: qsTr("Go back to the built-in driver?")
        text: qsTr("The driver is removed. After a restart MaxOS uses the one it brings along.")
        accept: qsTr("Remove the driver")
        onAccepted: work.go("remove", what)
    }
    Ask { id: done; icon: "ui:check-circle"; title: qsTr("The driver is ready"); text: qsTr("It is used after a restart."); accept: qsTr("Restart now"); cancel: qsTr("Later"); onAccepted: Session.restart() }
    Ask { id: bad; icon: "ui:warning"; title: qsTr("This did not work"); cancel: "" }
    Job { id: look; auto: true; command: ["maxos-drivers", "--json"]; onFinished: (code, output) => root.read(output) }
    Job {
        id: work
        property var result: ({})
        function go(action, what) { result = {}; root.part = -1; root.step = ""; run(["pkexec", "/usr/lib/maxos/drivers-admin", action, what]) }
        onLine: text => { try { const s = JSON.parse(text); if (s.done) result = s; else { root.part = s.part ?? -1; root.step = s.text ?? "" } } catch (e) {} }
        onFinished: (code, output, error) => {
            look.run()
            if (code === 0 && result.restart && !result.code)
                done.open()
            else if (code !== 0 && code !== 126) {
                bad.text = error || output
                bad.open()
            }
        }
    }
}
