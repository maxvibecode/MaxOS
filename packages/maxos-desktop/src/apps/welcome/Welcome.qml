import QtQuick
import QtQuick.Window
import MaxOS

// The first thing people see: from the USB drive "try or install", on an installed system a short tour
AppFrame {
    id: root
    title: qsTr("Welcome")
    width: 940
    height: live ? 552 : Math.max(560, Math.min(700, Screen.height - 130))
    minimumWidth: 700
    minimumHeight: 540
    property int step: 0
    readonly property bool live: Session.live
    readonly property var pages: live ? ["WelcomeLive"] : ["WelcomeLook", "WelcomeThings", "WelcomeKeys"]
    readonly property string firstName: Session.fullName.split(" ")[0]
    function status() { return pages[step] }
    function next() {
        if (step === pages.length - 1)
            Qt.quit()
        else
            step++
    }

    Item {
        id: head
        width: parent.width
        height: Math.round(parent.height * 0.28)
        clip: true
        Wallpaper { width: parent.width; height: Math.round(parent.width * 0.5625); y: Math.round((parent.height - height) * 0.62); source: Theme.wallpaper; mode: "fill"; color: Theme.solid }
        Rectangle { anchors.fill: parent; color: "#080a12"; opacity: 0.34 }
        Icon { id: logo; x: 40; anchors.verticalCenter: parent.verticalCenter; name: "maxos"; size: 66 }
        Column {
            anchors { left: logo.right; leftMargin: 24; right: parent.right; rightMargin: 30; verticalCenter: parent.verticalCenter }
            spacing: 5
            Txt { width: parent.width; text: root.live || root.firstName === "" ? qsTr("Welcome to MaxOS") : qsTr("Hello, %1").arg(root.firstName); color: "#ffffff"; px: 32; font.weight: Font.DemiBold }
            Txt { width: parent.width; text: root.live ? qsTr("Look around as long as you like. Nothing on this computer has changed.") : qsTr("MaxOS is ready. Three quick steps, or skip them."); color: "#e4e8f4"; px: Theme.fontSize + 2 }
        }
    }
    Loader {
        id: stage
        anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: foot.top }
        source: root.pages[root.step] + ".qml"
        focus: true
        Keys.onReturnPressed: root.next()
        Keys.onEnterPressed: root.next()
        onLoaded: {
            arrive.restart()
            stage.forceActiveFocus()
        }
        ParallelAnimation {
            id: arrive
            NumberAnimation { target: stage.item; property: "opacity"; from: 0; to: 1; duration: Theme.ms(170) }
            NumberAnimation { target: stage.item; property: "x"; from: 16; to: 0; duration: Theme.ms(220); easing.type: Easing.OutCubic }
        }
    }
    Item {
        id: foot
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: root.live ? 0 : 70
        visible: height > 0
        Row {
            x: 40
            anchors.verticalCenter: parent.verticalCenter
            spacing: 8
            Repeater {
                model: root.pages
                Rectangle { required property int index; width: index === root.step ? 22 : 8; height: 8; radius: 4; color: index === root.step ? Theme.accent : Theme.textFaint; Behavior on width { NumberAnimation { duration: Theme.ms(160) } } }
            }
        }
        Row {
            anchors { right: parent.right; rightMargin: 40; verticalCenter: parent.verticalCenter }
            spacing: 10
            Btn { visible: root.step === 0; kind: "subtle"; text: qsTr("Skip"); implicitHeight: 38; pad: 20; onClicked: Qt.quit() }
            Btn { visible: root.step > 0; text: qsTr("Back"); implicitHeight: 38; pad: 20; onClicked: root.step-- }
            Btn { kind: "primary"; text: root.step === root.pages.length - 1 ? qsTr("Start using MaxOS") : qsTr("Next"); implicitHeight: 38; pad: 24; onClicked: root.next() }
        }
    }
}
