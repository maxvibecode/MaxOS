import QtQuick
import MaxOS

AppFrame {
    id: root
    title: qsTr("App Store")
    width: 1200
    height: 800
    minimumWidth: 620
    readonly property bool narrow: width < 880

    // ID | --updates | --remove ID | --install FILE | --install-id SOURCE:ID
    function opened(args) {
        Shop.hidden = false
        const what = args[0] ?? "", more = args[1] ?? ""
        if (what === "--updates") {
            Shop.go("updates")
        } else if (what === "--remove") {
            Shop.wanted = more
            Shop.go("installed")
        } else if (what === "--install" && more !== "") {
            Shop.look({ source: "", id: more, name: more.split("/").pop(), file: more })
        } else if (what !== "" && (what === "--install-id" ? more : what) !== "") {
            const id = what === "--install-id" ? more : what
            const at = id.indexOf(":")
            Shop.look({ source: at > 0 ? id.slice(0, at) : id.includes(".") ? "flatpak" : "system", id: id.slice(at + 1), name: id.slice(at + 1).split(".").pop() })
        }
    }
    Component.onCompleted: opened(startArguments)
    function place(where) {
        pause.stop()
        find.text = ""
        Shop.go(where)
    }
    // Closing the window doesn't break off an installation
    onClosing: close => {
        if (Shop.now) {
            close.accepted = false
            Shop.hidden = true
            root.hide()
        }
    }
    Timer { interval: 2500; running: true; onTriggered: if (Shop.updates === null) Shop.check() }

    Item {
        id: side
        width: root.narrow ? 64 : 236
        height: parent.height
        Field {
            id: find
            visible: !root.narrow
            x: 14
            y: 16
            width: parent.width - 28
            icon: "ui:search"
            hint: qsTr("Find an app")
            clearable: true
            onEdited: text => { if (text.trim().length > 1) pause.restart(); else { pause.stop(); if (text === "" && Shop.page.startsWith("search:")) Shop.go("front") } }
            onAccepted: { pause.stop(); search() }
            input.Keys.onEscapePressed: { text = ""; edited("") }
            function search() { if (text.trim() !== "" && Shop.page !== "search:" + text.trim()) Shop.go("search:" + text.trim()); else Shop.look(null) }
            Timer { id: pause; interval: 550; onTriggered: find.search() }
        }
        Column {
            x: 10
            y: root.narrow ? 14 : find.y + find.height + 14
            width: parent.width - 20
            spacing: 2
            SideTab { label: qsTr("Discover"); icon: "ui:home"; narrow: root.narrow; on: Shop.page === "front"; onClicked: root.place("front") }
            Item { width: 1; height: 8 }
            Repeater {
                model: Shop.kinds
                SideTab { required property var modelData; label: modelData.name; icon: modelData.icon; narrow: root.narrow; on: Shop.page === "kind:" + modelData.id; onClicked: root.place("kind:" + modelData.id) }
            }
            Item { width: 1; height: 8 }
            Rectangle { x: 6; width: parent.width - 12; height: 1; color: Theme.line; opacity: 0.7 }
            Item { width: 1; height: 8 }
            SideTab { label: qsTr("Installed"); icon: "ui:apps"; narrow: root.narrow; on: Shop.page === "installed"; onClicked: root.place("installed") }
            SideTab {
                label: qsTr("Updates")
                icon: "ui:refresh"
                narrow: root.narrow
                on: Shop.page === "updates"
                onClicked: root.place("updates")
                Rectangle {
                    visible: Shop.fresh > 0
                    anchors { right: parent.right; rightMargin: root.narrow ? 4 : 10; verticalCenter: parent.verticalCenter; verticalCenterOffset: root.narrow ? -9 : 0 }
                    width: Math.max(height, number.implicitWidth + 12)
                    height: root.narrow ? 16 : 20
                    radius: height / 2
                    color: Theme.accent
                    Txt { id: number; anchors.centerIn: parent; text: Shop.fresh; color: Theme.onAccent; px: Theme.fontSize - (root.narrow ? 3 : 2); strong: true }
                }
            }
        }
        // What is going on, wherever somebody is in the store
        Tap {
            visible: Shop.now !== null && !root.narrow
            x: 14
            width: parent.width - 28
            height: 62
            anchors { bottom: parent.bottom; bottomMargin: 14 }
            label: Shop.now?.app.name ?? ""
            onClicked: Shop.now.verb === "update" ? Shop.go("updates") : Shop.look(Shop.now.app)
            Rectangle { anchors.fill: parent; radius: Theme.radius; color: parent.hovered ? Theme.cardHover : Theme.card; border { width: 1; color: Theme.line } }
            Column {
                anchors { left: parent.left; right: parent.right; margins: 13; verticalCenter: parent.verticalCenter }
                spacing: 7
                Txt { width: parent.width; text: (Shop.now?.app.name ?? "") + (Shop.waiting.length ? " " + qsTr("and %n more", "", Shop.waiting.length) : ""); font.weight: Font.Medium; px: Theme.fontSize - 1 }
                Progress { width: parent.width; height: 5; part: Shop.part }
            }
        }
    }
    Rectangle { x: side.width; width: 1; height: parent.height; color: Theme.line; opacity: 0.7 }
    Loader {
        id: stage
        anchors { left: side.right; leftMargin: 1; right: parent.right; top: parent.top; bottom: parent.bottom }
        source: Shop.page === "front" ? "StoreFront.qml" : Shop.page === "updates" ? "StoreUpdates.qml" : Shop.page === "installed" ? "StoreInstalled.qml" : "StoreList.qml"
        enabled: Shop.app === null
        visible: !detail.active || detail.opacity < 1
        onLoaded: arrive.restart()
        ParallelAnimation {
            id: arrive
            NumberAnimation { target: stage.item; property: "opacity"; from: 0; to: 1; duration: Theme.ms(150) }
            NumberAnimation { target: stage.item; property: "y"; from: 9; to: 0; duration: Theme.ms(190); easing.type: Easing.OutCubic }
        }
    }
    Loader {
        id: detail
        anchors.fill: stage
        active: Shop.app !== null
        source: "StoreDetail.qml"
        focus: active
        opacity: status === Loader.Ready ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.ms(130) } }
        Keys.onEscapePressed: Shop.look(null)
    }
    Shortcut { sequences: ["Ctrl+F", "Ctrl+K"]; onActivated: find.take() }
    Shortcut { sequences: ["Alt+Left", "Back"]; enabled: Shop.app !== null; onActivated: Shop.look(null) }
}
