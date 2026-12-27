import QtQuick
import MaxOS

// Real Windows in a virtual machine, for the programs that nothing else can run
SetPage {
    id: root
    title: qsTr("Windows machine")
    note: now === null || now.state === "none" ? qsTr("Some programs only run in real Windows. MaxOS can set one up in a virtual machine and show its programs as windows on your desktop.") : ""
    property var now: null // what maxos-winvm status says
    property string iso
    property var editions: null
    property string edition
    property string trouble
    readonly property var chosen: (editions ?? []).find(e => String(e.index) === edition) ?? null
    readonly property bool working: make.running
    readonly property real spare: now ? now.free / 1073741824 : 0
    function gigabytes(bytes) { return qsTr("%1 GB").arg((bytes / 1073741824).toFixed(bytes < 10737418240 ? 1 : 0)) }
    function set(what) { change.run(["maxos-winvm", "set", what]) }

    Job { id: status; command: ["maxos-winvm", "status", "--json"]; auto: true; onFinished: (code, output) => { try { root.now = JSON.parse(output) } catch (e) {} } }
    Timer { running: root.now !== null; repeat: true; interval: 2500; onTriggered: status.run() }
    Job { id: change; onFinished: (code, output, error) => { root.trouble = code === 0 ? "" : error; status.run() } }
    Job {
        id: look
        onFinished: (code, output, error) => {
            let found = null
            try { found = JSON.parse(output) } catch (e) {}
            if (Array.isArray(found)) {
                root.editions = found
                root.edition = String((found.find(e => e.edition === "Professional") ?? found[0]).index)
                root.trouble = ""
            } else {
                root.iso = ""
                root.trouble = found?.error || error || qsTr("This file could not be read.")
            }
        }
    }
    Job {
        id: make
        property real part: 0
        property string step
        onLine: text => {
            try {
                const said = JSON.parse(text)
                if (said.error !== undefined) root.trouble = said.error
                else { part = said.part; step = said.text }
            } catch (e) {}
        }
        onFinished: (code, output, error) => { if (code !== 0 && root.trouble === "") root.trouble = error || qsTr("Windows could not be set up."); key.text = ""; status.run() }
    }
    FilePicker { id: picker; title: qsTr("Choose the disc image of Windows"); acceptText: qsTr("Choose"); filters: [qsTr("Disc images") + "|*.iso"]; onPicked: file => { root.iso = file; root.editions = null; look.run(["maxos-winvm", "look", "--json", file]) } }

    // ---------------------------------------------------------------- there is no Windows yet
    SetGroup {
        visible: root.now !== null && root.now.state === "none"
        title: qsTr("What it needs")
        Line {
            icon: root.now?.obstacle ? "ui:error" : "ui:check-circle"
            tint: root.now?.obstacle ? Theme.danger : Theme.good
            title: qsTr("This computer")
            note: root.now?.obstacle ? root.now.obstacle : qsTr("Its processor and memory are fine. Windows gets %1 GB of memory while it runs, and gives it back afterwards.").arg((root.now?.suggest.memory ?? 0) / 1024)
        }
        Line {
            icon: root.spare < 30 ? "ui:error" : "ui:check-circle"
            tint: root.spare < 30 ? Theme.danger : Theme.good
            title: qsTr("Space on the disk")
            note: root.spare < 30 ? qsTr("Windows needs at least 30 GB. Only %1 GB are free.").arg(Math.floor(root.spare)) : qsTr("Windows takes about 25 GB. %1 GB are free.").arg(Math.floor(root.spare))
        }
        Line {
            icon: "ui:key"
            title: qsTr("Your own Windows license")
            note: qsTr("MaxOS brings no Windows with it. You can use a license you own, and Windows can also be installed first and activated later.")
        }
    }
    SetGroup {
        visible: root.now !== null && root.now.state === "none" && !root.now.obstacle
        enabled: !root.working
        title: qsTr("Set it up")
        Line {
            icon: "ui:disc"
            title: qsTr("The disc image of Windows")
            note: root.iso !== "" ? root.iso.split("/").pop() + (look.running ? qsTr(" · looking at it") : "") : qsTr("Microsoft offers it for download: Windows 11, disk image (ISO) for x64")
            Btn { text: qsTr("Microsoft's page"); icon: "ui:external"; visible: root.iso === ""; onClicked: Apps.open("https://www.microsoft.com/software-download/windows11") }
            Btn { text: root.iso === "" ? qsTr("Choose file") : qsTr("Change"); kind: root.iso === "" ? "primary" : "normal"; busy: look.running; onClicked: picker.open() }
        }
        Line {
            visible: root.editions !== null
            icon: "ui:windows"
            title: qsTr("Edition")
            note: root.chosen && !root.chosen.single ? qsTr("Home editions can only show their whole desktop. Pro, Education and Enterprise also show single programs as windows of MaxOS.") : qsTr("Choose the one your license is for")
            Choice { implicitWidth: 230; listWidth: 300; value: root.edition; options: (root.editions ?? []).map(e => ({ value: String(e.index), text: e.name })); onChosen: v => root.edition = v }
        }
        Line {
            visible: root.editions !== null
            icon: "ui:key"
            title: qsTr("Product key")
            note: key.wrong ? qsTr("A key has 25 letters and digits") : qsTr("Can stay empty. Windows then asks for it.")
            Field { id: key; readonly property bool wrong: text !== "" && !/^\s*([A-Za-z0-9]{5}-?){5}\s*$/.test(text); implicitWidth: 330; bad: wrong; hint: "XXXXX-XXXXX-XXXXX-XXXXX-XXXXX" }
        }
        Line {
            visible: root.editions !== null
            icon: "ui:check"
            title: qsTr("I have a license for this Windows and accept Microsoft's license terms")
            note: qsTr("The setup of Windows is answered for you, also this question")
            Toggle { id: agreed; label: qsTr("Accept the license terms"); onToggled: value => on = value }
        }
        Line {
            visible: root.editions !== null
            title: root.working ? make.step : qsTr("The setup takes 15 to 30 minutes in a window of its own")
            note: root.working ? "" : root.now?.missing.length ? qsTr("The virtual machine itself is loaded first, about 10 MB.") : qsTr("You can go on working meanwhile.")
            Progress { visible: root.working; width: 180; part: make.part; anchors.verticalCenter: parent?.verticalCenter }
            Btn {
                kind: "primary"
                text: qsTr("Set up Windows")
                visible: !root.working
                enabled: agreed.on && !key.wrong && root.spare >= 30
                onClicked: {
                    root.trouble = ""
                    make.run(["maxos-winvm", "make", root.iso, "edition=" + root.edition], key.text.replace(/[^A-Za-z0-9]/g, "").replace(/(.{5})(?=.)/g, "$1-") + "\n")
                }
            }
        }
    }

    // ---------------------------------------------------------------- there is one
    Card {
        visible: root.now !== null && root.now.state !== "none"
        width: parent.width
        pad: 22
        Item {
            width: parent.width
            height: 68
            Icon { id: mark; name: "org.maxos.WindowsApps"; size: 64; anchors.verticalCenter: parent.verticalCenter }
            Column {
                anchors { left: mark.right; leftMargin: 18; right: buttons.left; rightMargin: 14; verticalCenter: parent.verticalCenter }
                spacing: 4
                Txt { width: parent.width; text: root.now?.edition ?? ""; px: Theme.fontSize + 6; strong: true }
                Txt {
                    width: parent.width
                    dim: true
                    wrapMode: Text.WordWrap
                    elide: Text.ElideNone
                    text: ({
                            off: root.now?.ready ? qsTr("Switched off. It starts by itself when a program needs it.") : qsTr("The setup was stopped before it was finished."),
                            installing: qsTr("Windows is being installed. Leave its window open; it closes by itself when everything is ready."),
                            starting: qsTr("Starting"),
                            running: qsTr("Running"),
                            stopping: qsTr("Shutting down")
                        })[root.now?.state ?? "off"] ?? ""
                }
            }
            Row {
                id: buttons
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                spacing: 8
                Btn { visible: root.now?.state === "running"; text: qsTr("Shut down"); busy: change.running; onClicked: change.run(["maxos-winvm", "stop"]) }
                Btn { visible: root.now?.ready ?? false; kind: "primary"; icon: "ui:monitor"; text: qsTr("Show its desktop"); onClicked: Apps.run(["maxos-winvm", "desktop"]) }
                Btn { visible: root.now?.state === "off" && !root.now?.ready; kind: "primary"; text: qsTr("Go on"); busy: change.running; onClicked: change.run(["maxos-winvm", "start"]) }
            }
        }
    }
    SetGroup {
        visible: root.now?.ready ?? false
        title: qsTr("Programs")
        Line {
            icon: "ui:apps"
            title: root.now?.single ? qsTr("%n program(s) in the Start menu", "", root.now?.programs ?? 0) : qsTr("This edition shows programs on its own desktop")
            note: root.now?.single ? qsTr("What you install inside Windows appears there. To install something, right-click its setup file and choose Windows under “Open with”.") : qsTr("Single programs as windows of MaxOS need Windows Pro, Education or Enterprise.")
        }
        Line { icon: "ui:folder"; title: qsTr("Your files"); note: qsTr("Your home folder is the network drive “MaxOS” in Windows, and the clipboard is shared") }
    }
    SetGroup {
        visible: root.now?.ready ?? false
        title: qsTr("How much it may use")
        Line {
            icon: "ui:memory"
            title: qsTr("Memory")
            note: root.now && root.now.state !== "off" ? qsTr("Counts from the next start of Windows") : qsTr("Only while it runs")
            Choice { value: root.now?.memory ?? 0; options: [3072, 4096, 6144, 8192, 12288, 16384, 24576, 32768].filter(m => m <= (root.now?.most.memory ?? 0) || m === root.now?.memory).map(m => ({ value: m, text: qsTr("%1 GB").arg(m / 1024) })); onChosen: v => root.set("memory=" + v) }
        }
        Line {
            icon: "ui:cpu"
            title: qsTr("Processors")
            Choice { value: root.now?.processors ?? 0; options: [2, 4, 6, 8, 12, 16].filter(n => n <= (root.now?.most.processors ?? 0) || n === root.now?.processors).map(n => ({ value: n, text: String(n) })); onChosen: v => root.set("processors=" + v) }
        }
        Line {
            visible: root.now?.single ?? false
            icon: "ui:sleep"
            title: qsTr("Shut down when no window is open")
            note: qsTr("Gives the memory back to MaxOS")
            Choice { value: root.now?.idle ?? 10; options: [{ value: 2, text: qsTr("After 2 minutes") }, { value: 10, text: qsTr("After 10 minutes") }, { value: 60, text: qsTr("After an hour") }, { value: 0, text: qsTr("Never") }]; onChosen: v => root.set("idle=" + v) }
        }
    }
    SetGroup {
        visible: root.now !== null && root.now.state !== "none"
        Line {
            icon: "ui:trash"
            title: qsTr("Delete this Windows")
            note: qsTr("It takes %1 on the disk").arg(root.gigabytes(root.now?.disk ?? 0))
            Btn { text: qsTr("Delete"); onClicked: sure.open() }
        }
    }
    Card {
        visible: root.trouble !== ""
        width: parent.width
        pad: 16
        Row {
            width: parent.width
            spacing: 12
            Icon { name: "ui:error"; size: 20; color: Theme.danger; anchors.verticalCenter: parent.verticalCenter }
            Txt { width: parent.width - 32; text: root.trouble; wrapMode: Text.WordWrap; elide: Text.ElideNone }
        }
    }
    Ask {
        id: sure
        icon: "ui:trash"
        danger: true
        title: qsTr("Delete this Windows?")
        text: qsTr("Everything inside it is gone: its programs, their settings and all files that are not in your home folder. This can't be undone.")
        accept: qsTr("Delete")
        onAccepted: { root.iso = ""; root.editions = null; change.run(["maxos-winvm", "delete"]) }
    }
}
