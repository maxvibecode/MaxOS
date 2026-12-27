import QtQuick
import MaxOS

// The system's helpers that run without a window
Item {
    id: root
    property var all: []
    property string only: "running"
    readonly property var shown: all.filter(s => (only === "all" || (only === "failed" ? s.active === "failed" : s.active === "active")) && (find.text === "" || (s.unit + " " + s.description).toLowerCase().includes(find.text.toLowerCase())))
    readonly property int broken: all.filter(s => s.active === "failed").length
    Job {
        id: load
        auto: true
        command: ["systemctl", "list-units", "--type=service", "--all", "--output=json", "--no-pager"]
        onFinished: (code, output) => { if (code === 0) root.all = JSON.parse(output).filter(s => s.load === "loaded").sort((a, b) => a.unit.localeCompare(b.unit)) }
    }
    Job { id: act; onFinished: (code, output, error) => { if (code !== 0 && error) { failed.text = error.trim(); failed.open() } load.run() } }
    Timer { interval: 5000; repeat: true; running: root.visible && !load.running && !menu.shown; onTriggered: load.run() }
    Row {
        id: bar
        x: 18
        y: 14
        spacing: 10
        Field { id: find; width: 260; icon: "ui:search"; hint: qsTr("Find a service"); clearable: true }
        Segments { value: root.only; options: [{ value: "running", text: qsTr("Running") }, { value: "failed", text: root.broken ? qsTr("Failed (%1)").arg(root.broken) : qsTr("Failed") }, { value: "all", text: qsTr("All") }]; onChosen: v => root.only = v }
    }
    ListView {
        id: list
        anchors { top: bar.bottom; topMargin: 12; left: parent.left; leftMargin: 12; right: parent.right; rightMargin: 14; bottom: parent.bottom; bottomMargin: 8 }
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        pixelAligned: true
        model: root.shown.length
        Wheel { view: list }
        ScrollMark { parent: list; view: list }
        delegate: Item {
            id: row
            required property int index
            readonly property var service: root.shown[index] ?? ({ unit: "", description: "", active: "", sub: "" })
            width: list.width
            height: 52
            Rectangle { anchors { fill: parent; topMargin: 1 } radius: Theme.radiusS; color: area.containsMouse ? Theme.card : "transparent" }
            Rectangle { x: 14; width: 9; height: 9; radius: 5; anchors.verticalCenter: parent.verticalCenter; color: row.service.active === "active" ? Theme.good : row.service.active === "failed" ? Theme.danger : Theme.textFaint }
            Column {
                anchors { left: parent.left; leftMargin: 38; right: state.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                spacing: 1
                Txt { width: parent.width; text: row.service.description || row.service.unit; font.weight: Font.Medium }
                Txt { width: parent.width; text: row.service.unit; dim: true; px: Theme.fontSize - 1 }
            }
            Txt { id: state; anchors { right: parent.right; rightMargin: 18; verticalCenter: parent.verticalCenter } dim: true; text: ({ running: qsTr("Running"), exited: qsTr("Done"), dead: qsTr("Off"), failed: qsTr("Failed") })[row.service.sub] ?? row.service.sub }
            MouseArea {
                id: area
                anchors.fill: parent
                hoverEnabled: true
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                onClicked: mouse => {
                    const unit = row.service.unit, on = row.service.active === "active"
                    menu.openAt(area, mouse.x, mouse.y, [
                        { text: qsTr("Start"), icon: "ui:play", enabled: !on, action: () => act.run(["systemctl", "start", unit]) },
                        { text: qsTr("Stop"), icon: "ui:stop", enabled: on, action: () => act.run(["systemctl", "stop", unit]) },
                        { text: qsTr("Restart"), icon: "ui:refresh", action: () => act.run(["systemctl", "restart", unit]) },
                        { separator: true },
                        { text: qsTr("Messages"), icon: "ui:text", action: () => Apps.run(["maxos-terminal", "-e", "journalctl", "-b", "-u", unit]) },
                    ])
                }
            }
        }
    }
    Txt { anchors.centerIn: list; visible: root.shown.length === 0 && !load.running; dim: true; text: root.only === "failed" ? qsTr("Nothing has failed") : qsTr("No service found") }
    Menu { id: menu }
    Ask { id: failed; icon: "ui:warning"; title: qsTr("That did not work"); cancel: "" }
}
