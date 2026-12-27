import QtQuick
import MaxOS

WelcomePage {
    title: qsTr("Make it yours")
    note: qsTr("Everything you change here shows at once. Settings has much more, such as fonts, icons, glass and sounds.")
    SetGroup {
        SetSegments { look: "mode"; icon: Theme.dark ? "ui:moon" : "ui:sun"; title: qsTr("Mode"); options: [{ value: "dark", text: qsTr("Dark"), icon: "ui:moon" }, { value: "light", text: qsTr("Light"), icon: "ui:sun" }] }
        Line {
            icon: "ui:brush"
            title: qsTr("Accent color")
            Repeater {
                model: ["#7aa2ff", "#4fc3f7", "#2ec4b6", "#6bd68a", "#f7b955", "#ff8a65", "#ff7eb6", "#b48cff"]
                Tap {
                    id: dot
                    required property string modelData
                    readonly property bool on: Qt.color(Setup.read("colors.accent", "", "#7aa2ff")) == Qt.color(modelData) // Theme.accent may be a readable shade of it
                    width: 28
                    height: 28
                    label: modelData
                    ringRadius: 14
                    onClicked: Theme.set("colors.accent", modelData)
                    Rectangle { anchors.centerIn: parent; width: dot.hovered || dot.on ? 28 : 24; height: width; radius: width / 2; color: dot.modelData; border { width: 1; color: Theme.line } }
                    Icon { visible: dot.on; anchors.centerIn: parent; name: "ui:check"; size: 15; color: "#10131c" }
                }
            }
        }
        SetSegments { look: "taskbar.align"; def: "center"; icon: "ui:taskbar"; title: qsTr("Start button and apps"); options: [{ value: "left", text: qsTr("Left") }, { value: "center", text: qsTr("In the middle") }] }
        SetSegments { look: "start.layout"; def: "grid"; icon: "ui:apps"; title: qsTr("Start menu"); options: [{ value: "grid", text: qsTr("Tiles") }, { value: "list", text: qsTr("List") }] }
    }
}
