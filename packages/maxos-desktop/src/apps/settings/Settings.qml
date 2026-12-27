import QtQuick
import MaxOS

AppFrame {
    id: root
    title: qsTr("Settings")
    width: 1160
    height: 780
    minimumWidth: 620
    readonly property bool narrow: width < 860

    function opened(args) {
        if (args.length > 0 && args[0] !== "")
            Setup.go(args[0], args[1])
    }
    Component.onCompleted: opened(startArguments)
    body.Keys.onPressed: event => { if (stage.item && stage.item.byKey) stage.item.byKey(event) }

    Item {
        id: side
        width: root.narrow ? 64 : 268
        height: parent.height
        Column {
            id: head
            x: 14
            y: 14
            width: parent.width - 28
            spacing: 14
            visible: !root.narrow
            Tap {
                width: parent.width
                height: 54
                label: qsTr("Your account")
                onClicked: Setup.go("accounts")
                Rectangle { anchors.fill: parent; radius: Theme.radiusM; color: parent.hovered ? Theme.card : "transparent" }
                Avatar { id: face; x: 6; anchors.verticalCenter: parent.verticalCenter; size: 40 }
                Column {
                    anchors { left: face.right; leftMargin: 12; right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter }
                    spacing: 1
                    Txt { width: parent.width; text: Session.fullName; strong: true; px: Theme.fontSize + 1 }
                    Txt { width: parent.width; text: Session.live ? qsTr("Trying MaxOS") : Session.hostName; dim: true; px: Theme.fontSize - 1 }
                }
            }
            Field {
                id: search
                width: parent.width
                icon: "ui:search"
                hint: qsTr("Find a setting")
                clearable: true
                onAccepted: if (list.pages.length > 0) { Setup.go(list.pages[0].page); text = "" }
                input.Keys.onEscapePressed: text = ""
            }
        }
        ListView {
            id: list
            anchors { top: root.narrow ? parent.top : head.bottom; topMargin: 10; bottom: parent.bottom; left: parent.left; right: parent.right }
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            pixelAligned: true
            // Pages with the name of their group in front, unless someone searches
            readonly property var pages: Finder.settings(search.text)
            model: {
                const out = []
                let group = ""
                for (const p of pages) {
                    if (search.text === "" && !root.narrow && p.group !== group)
                        out.push({ head: p.group, page: "", title: "", icon: "" })
                    group = p.group
                    out.push(p)
                }
                return out
            }
            topMargin: 4
            bottomMargin: 14
            delegate: Tap {
                id: row
                required property var modelData
                readonly property bool on: Setup.page === modelData.page
                readonly property bool head: !!modelData.head
                width: list.width
                height: head ? 40 : 38
                enabled: !head
                label: modelData.title
                ringRadius: 0
                tip: root.narrow ? modelData.title : ""
                onClicked: { Setup.go(modelData.page); search.text = "" }
                Txt { visible: row.head; x: 22; anchors { bottom: parent.bottom; bottomMargin: 7 } text: row.modelData.head ?? ""; dim: true; px: Theme.fontSize - 1; font.weight: Font.Medium }
                Rectangle {
                    anchors { fill: parent; topMargin: 1; bottomMargin: 1; leftMargin: 10; rightMargin: 12 }
                    visible: !row.head
                    radius: Theme.radiusM
                    color: row.on ? Theme.cardHover : row.hovered ? Theme.card : "transparent"
                }
                Rectangle { visible: row.on; x: 10; width: 3; height: 17; radius: 2; anchors.verticalCenter: parent.verticalCenter; color: Theme.accent }
                Icon { id: mark; visible: !row.head; x: 23; anchors.verticalCenter: parent.verticalCenter; name: row.modelData.icon; size: 19; color: row.on ? Theme.accent : Theme.textDim }
                Txt {
                    visible: !root.narrow
                    anchors { left: mark.right; leftMargin: 13; right: parent.right; rightMargin: 18; verticalCenter: parent.verticalCenter }
                    text: row.modelData.title
                    font.weight: row.on ? Font.DemiBold : Font.Normal
                }
            }
            Txt { anchors { top: parent.top; topMargin: 24; horizontalCenter: parent.horizontalCenter } visible: list.count === 0; dim: true; text: qsTr("Nothing found") }
            Wheel { view: list }
            ScrollMark { parent: list; view: list }
        }
    }
    Rectangle { x: side.width; width: 1; height: parent.height; color: Theme.line; opacity: 0.7 }
    Loader {
        id: stage
        anchors { left: side.right; leftMargin: 1; right: parent.right; top: parent.top; bottom: parent.bottom }
        source: "Page" + Setup.page[0].toUpperCase() + Setup.page.slice(1) + ".qml"
        focus: true
        onLoaded: arrive.restart()
        ParallelAnimation {
            id: arrive
            NumberAnimation { target: stage.item; property: "opacity"; from: 0; to: 1; duration: Theme.ms(150) }
            NumberAnimation { target: stage.item; property: "y"; from: 9; to: 0; duration: Theme.ms(190); easing.type: Easing.OutCubic }
        }
    }
    Connections {
        target: Setup
        function onShown(page) {
            const at = list.model.findIndex(e => e.page === page)
            if (at >= 0)
                list.positionViewAtIndex(at, ListView.Contain)
        }
    }
}
