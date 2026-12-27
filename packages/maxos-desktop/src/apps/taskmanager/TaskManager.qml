import QtQuick
import MaxOS

AppFrame {
    id: root
    title: qsTr("Task Manager")
    width: 1040
    height: 700
    minimumWidth: 560
    property string page: Prefs.get("taskmanager.page", "programs")
    readonly property bool narrow: width < 800
    function opened(args) { if (args.length && args[0]) page = args[0] }
    Component.onCompleted: opened(startArguments)
    Binding { target: Meter; property: "active"; value: root.visible && root.visibility !== Window.Minimized }
    function go(what) { page = what; Prefs.set("taskmanager.page", what) }

    Column {
        id: side
        x: 10
        y: 12
        width: root.narrow ? 46 : 196
        spacing: 2
        SideTab { label: qsTr("Programs"); icon: "ui:apps"; narrow: root.narrow; on: root.page === "programs"; onClicked: root.go("programs") }
        SideTab { label: qsTr("Performance"); icon: "ui:activity"; narrow: root.narrow; on: root.page === "performance"; onClicked: root.go("performance") }
        SideTab { label: qsTr("Startup apps"); icon: "ui:bolt"; narrow: root.narrow; on: root.page === "startup"; onClicked: root.go("startup") }
        SideTab { label: qsTr("Services"); icon: "ui:sliders"; narrow: root.narrow; on: root.page === "services"; onClicked: root.go("services") }
    }
    Column {
        visible: !root.narrow
        anchors { left: side.left; leftMargin: 14; bottom: parent.bottom; bottomMargin: 18 }
        spacing: 3
        Txt { dim: true; px: Theme.fontSize - 1; text: qsTr("%1 processes").arg(Processes.total) }
        Txt { dim: true; px: Theme.fontSize - 1; text: qsTr("%n thread(s)", "", Processes.threads) }
    }
    Rectangle { x: side.x + side.width + 9; width: 1; height: parent.height; color: Theme.line; opacity: 0.7 }
    Loader {
        anchors { fill: parent; leftMargin: side.x + side.width + 10 }
        source: ({ programs: "TaskPrograms.qml", performance: "TaskPerformance.qml", startup: "PageStartup.qml", services: "TaskServices.qml" })[root.page]
    }
}
