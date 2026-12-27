import QtQuick
import MaxOS

// A program that is not there from the start: one click installs it, the next one opens it
Line {
    id: root
    property string app // the name of its .desktop file
    property string source: app // what "app install" calls it
    property string program // its command, when it has no entry in the menu
    property var command: [] // how to start it, when that is not simply opening it
    property string missing: qsTr("%1 It is not installed yet.").arg(about)
    property string about
    property string open: qsTr("Open")
    readonly property bool here: (Apps.revision, get.running, program ? Apps.has(program) : !!Apps.info(app).name)
    note: here ? about : missing
    Btn {
        text: root.here ? root.open : qsTr("Install")
        busy: get.running
        onClicked: !root.here ? get.run(["app", "install", "--yes", "--quiet", root.source]) : root.command.length ? Apps.run(root.command) : Apps.launch(root.app)
    }
    Job { id: get; onFinished: (code, output, error) => { if (code !== 0) { bad.text = error || output; bad.open() } } }
    Ask { id: bad; title: qsTr("%1 could not be installed").arg(root.title); cancel: "" }
}
