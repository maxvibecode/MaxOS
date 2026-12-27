import QtQuick
import MaxOS

AppFrame {
    id: root
    title: qsTr("Windows Apps")
    width: 1040
    height: 720
    minimumWidth: 580
    property string page: "programs"
    readonly property bool narrow: width < 800
    function opened(args) { if (args[0] === "--machine") page = "machine"; else if (args[0] === "--tools") page = "tools" }
    Component.onCompleted: opened(startArguments)
    Column {
        id: side
        x: 10
        y: 12
        width: root.narrow ? 46 : 208
        spacing: 2
        SideTab { label: qsTr("Programs"); icon: "ui:windows-app"; narrow: root.narrow; on: root.page === "programs"; onClicked: root.page = "programs" }
        SideTab { label: qsTr("Windows machine"); icon: "ui:computer"; narrow: root.narrow; on: root.page === "machine"; onClicked: root.page = "machine" }
        SideTab { label: qsTr("Tools"); icon: "ui:wrench"; narrow: root.narrow; on: root.page === "tools"; onClicked: root.page = "tools" }
    }
    Rectangle { x: side.x + side.width + 9; width: 1; height: parent.height; color: Theme.line; opacity: 0.7 }
    Loader {
        anchors { fill: parent; leftMargin: side.x + side.width + 10 }
        source: ({ programs: "WinPrograms.qml", machine: "WinMachine.qml", tools: "WinTools.qml" })[root.page]
    }
}
