import QtQuick
import QtQuick.Window
import MaxOS

// Puts MaxOS on this computer, in a few steps
AppFrame {
    id: root
    title: qsTr("Install MaxOS")
    width: 1060
    height: Math.max(560, Math.min(800, Screen.height - 130))
    minimumWidth: 720
    minimumHeight: 560
    readonly property var steps: [
        { title: qsTr("Language and keyboard"), page: "InstLanguage" },
        { title: qsTr("Drive"), page: "InstDrive" },
        { title: qsTr("Your account"), page: "InstYou" },
        { title: qsTr("Check and install"), page: "InstCheck" },
    ]
    readonly property bool working: InstallPlan.step === 4
    readonly property bool finished: InstallPlan.step >= 5
    readonly property var pages: steps.map(s => s.page).concat(["InstWork", "InstDone"])
    onClosing: close => {
        if (working) {
            close.accepted = false
            stay.open()
        }
    }
    // "maxos-installer --answers JSON" fills in choices beforehand. The person still sees
    // every step and confirms the last one.
    property var answers: ({})
    function fill() {
        for (const key in answers)
            if (key in InstallPlan)
                InstallPlan[key] = answers[key]
    }
    function opened(args) {
        const at = args.indexOf("--answers")
        if (at >= 0 && at + 1 < args.length) {
            answers = JSON.parse(args[at + 1])
            fill()
        }
    }
    function status() {
        const page = pages[InstallPlan.step] + (stage.item?.ready === false || (InstallPlan.step === 1 && !InstallPlan.loaded) ? " waiting" : " ready")
        return InstallPlan.step === 1 && InstallPlan.loaded ? page + " " + (InstallPlan.mode || "none") + " " + (InstallPlan.disk?.beside?.problem || "fine") : page
    }
    function back() {
        stage.item?.leave?.()
        InstallPlan.step--
    }
    Shortcut { sequence: "Alt+Left"; enabled: before.visible; onActivated: root.back() }
    // A line of text says itself what Enter does there, and still hands the key on
    function enter() {
        if (finished) {
            Session.restart()
            return
        }
        if (go.enabled && go.visible && !(root.activeFocusItem instanceof TextInput))
            advance()
    }
    function advance() {
        const page = stage.item
        if (page.ready === false)
            return
        if (page.agree) {
            page.agree()
            return
        }
        page.leave?.()
        InstallPlan.step++
    }

    Item {
        id: side
        width: root.width < 860 ? 0 : 258
        height: parent.height
        clip: true
        visible: width > 0
        Rectangle { anchors.fill: parent; color: Theme.alpha(Theme.text, 0.025) }
        Icon { id: logo; x: 26; y: 30; name: "maxos"; size: 44 }
        Txt { anchors { left: logo.right; leftMargin: 13; verticalCenter: logo.verticalCenter } text: "MaxOS"; px: 23; font.weight: Font.DemiBold }
        Column {
            x: 26
            y: 122
            width: parent.width - 46
            spacing: 6
            Repeater {
                model: root.steps
                Item {
                    id: line
                    required property int index
                    required property var modelData
                    readonly property bool now: InstallPlan.step === index || (index === 3 && root.working)
                    readonly property bool past: InstallPlan.step > index && !now
                    width: parent.width
                    height: 42
                    Rectangle {
                        id: dot
                        width: 26
                        height: 26
                        radius: 13
                        anchors.verticalCenter: parent.verticalCenter
                        color: line.now ? Theme.accent : line.past ? Theme.alpha(Theme.accent, 0.22) : Theme.card
                        border { width: line.now || line.past ? 0 : 1; color: Theme.line }
                        Txt { anchors.centerIn: parent; visible: !line.past; text: line.index + 1; px: 12; font.weight: Font.DemiBold; color: line.now ? Theme.onAccent : Theme.textDim }
                        Icon { anchors.centerIn: parent; visible: line.past; name: "ui:check"; size: 15; color: Theme.accent }
                    }
                    Txt { anchors { left: dot.right; leftMargin: 14; right: parent.right; verticalCenter: parent.verticalCenter } text: line.modelData.title; color: line.now ? Theme.text : Theme.textDim; font.weight: line.now ? Font.DemiBold : Font.Normal }
                }
            }
        }
        Txt {
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 26 }
            dim: true
            px: Theme.fontSize - 1
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
            text: qsTr("Nothing on this computer changes before the last step.")
            visible: InstallPlan.step < 4
        }
        Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: Theme.line; opacity: 0.7 }
    }
    Loader {
        id: stage
        anchors { left: side.right; right: parent.right; top: parent.top; bottom: foot.top }
        source: root.pages[InstallPlan.step] + ".qml"
        focus: true
        Keys.onReturnPressed: root.enter()
        Keys.onEnterPressed: root.enter()
        onLoaded: {
            arrive.restart()
            stage.forceActiveFocus()
            item.begin?.()
        }
        ParallelAnimation {
            id: arrive
            NumberAnimation { target: stage.item; property: "opacity"; from: 0; to: 1; duration: Theme.ms(170) }
            NumberAnimation { target: stage.item; property: "x"; from: 16; to: 0; duration: Theme.ms(220); easing.type: Easing.OutCubic }
        }
    }
    Connections {
        target: stage.item
        ignoreUnknownSignals: true
        function onDone() { Qt.callLater(root.advance) }
    }
    Item {
        id: foot
        anchors { left: side.right; right: parent.right; bottom: parent.bottom }
        height: InstallPlan.step < 4 ? 74 : 0
        visible: height > 0
        Rectangle { width: parent.width; height: 1; color: Theme.line; opacity: 0.7 }
        Txt { anchors { left: parent.left; leftMargin: 32; right: buttons.left; rightMargin: 16; verticalCenter: parent.verticalCenter } text: stage.item?.hint ?? ""; dim: true; wrapMode: Text.WordWrap; elide: Text.ElideNone; px: Theme.fontSize - 1 }
        Row {
            id: buttons
            anchors { right: parent.right; rightMargin: 32; verticalCenter: parent.verticalCenter }
            spacing: 10
            Btn { id: before; visible: InstallPlan.step > 0; text: qsTr("Back"); implicitHeight: 38; pad: 22; onClicked: root.back() }
            Btn {
                id: go
                kind: stage.item?.danger ? "danger" : "primary"
                text: stage.item?.accept ?? qsTr("Next")
                implicitHeight: 38
                pad: 26
                enabled: stage.item?.ready ?? true
                onClicked: root.advance()
            }
        }
    }
    Ask {
        id: stay
        icon: "ui:warning"
        title: qsTr("MaxOS is being installed")
        text: qsTr("Stopping now would leave the drive unusable until you install again. It takes only a few minutes.")
        accept: qsTr("Keep installing")
        cancel: ""
    }
    Job {
        id: look
        auto: true
        command: ["pkexec", "/usr/bin/maxos-install", "disks"]
        onFinished: (code, output) => {
            try {
                const found = JSON.parse(output.trim().split("\n").pop())
                InstallPlan.error = found.error ?? ""
                InstallPlan.firmware = found.firmware
                InstallPlan.place(found.disks)
                root.fill()
            } catch (e) {
                InstallPlan.error = qsTr("The drives of this computer could not be read.")
                InstallPlan.loaded = true
            }
        }
    }
    Connections {
        target: InstallPlan
        function onLoadedChanged() { if (!InstallPlan.loaded) look.run() }
    }
    Component.onCompleted: {
        opened(startArguments)
        const layouts = Prefs.get("keyboard.layouts", ["us"])
        InstallPlan.keyboard = layouts[0]
        InstallPlan.timezone = Region.timezone === "Etc/UTC" ? Region.zoneFor(InstallPlan.language) : Region.timezone
    }
}
