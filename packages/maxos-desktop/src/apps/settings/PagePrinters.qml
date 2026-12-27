import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Printers and scanners")
    property var printers: []
    property string standard
    function refresh() { if (!scan.running) scan.run() }
    Timer { interval: 8000; repeat: true; running: root.visible; onTriggered: root.refresh() }
    SetGroup {
        title: qsTr("Printers")
        note: qsTr("Printers in your network and on USB show up by themselves. There is nothing to install for most of them.")
        Line { visible: root.printers.length === 0; height: visible ? implicitHeight : 0; icon: "ui:search"; title: scan.running ? qsTr("Looking for printers…") : qsTr("No printer found yet"); note: qsTr("Switch the printer on and connect it to the same network, or plug it in.") }
        Repeater {
            model: root.printers
            Line {
                id: row
                required property var modelData
                icon: "ui:printer"
                title: modelData.name.replace(/_/g, " ")
                note: [modelData.name === root.standard ? qsTr("Standard printer") : "", modelData.jobs > 0 ? qsTr("%n document(s) waiting", "", modelData.jobs) : "", modelData.state].filter(t => t).join("  ·  ")
                Btn { visible: row.modelData.jobs > 0; text: qsTr("Cancel printing"); onClicked: act.run(["cancel", "-a", row.modelData.name]) }
                Btn { visible: row.modelData.name !== root.standard; text: qsTr("Make standard"); onClicked: act.run(["lpoptions", "-d", row.modelData.name]) }
                Btn { text: qsTr("Test page"); onClicked: act.run(["lp", "-d", row.modelData.name, "/usr/share/cups/data/default-testpage.pdf"]) }
            }
        }
        Line { icon: "ui:plus"; title: qsTr("Add an older printer"); note: qsTr("For printers that need a driver"); link: true; onClicked: Apps.run(["system-config-printer"]) }
    }
    SetGroup {
        title: qsTr("Scanners")
        SetPart { app: "simple-scan"; icon: "ui:scanner"; title: qsTr("Document Scanner"); about: qsTr("Finds scanners in your network and on USB.") }
    }
    Job {
        id: scan
        auto: true
        command: ["sh", "-c", "lpstat -e 2>/dev/null; echo ---; lpstat -d 2>/dev/null; echo ---; lpstat -o 2>/dev/null; echo ---; LC_ALL=C lpstat -p 2>/dev/null"]
        onFinished: (code, output) => {
            const parts = output.split("---\n").map(p => p.trim().split("\n").filter(l => l))
            const d = (parts[1]?.[0] ?? "").match(/: (.+)$/)
            root.standard = d ? d[1].trim() : ""
            root.printers = (parts[0] ?? []).map(name => ({ name, jobs: (parts[2] ?? []).filter(l => l.startsWith(name + "-")).length, state: (parts[3] ?? []).some(l => l.startsWith("printer " + name + " disabled")) ? qsTr("Paused") : "" }))
        }
    }
    Job { id: act; onFinished: root.refresh() }
}
