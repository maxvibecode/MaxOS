import QtQuick
import MaxOS

Item {
    id: root
    property string chosen: ""
    property string chosenName: ""
    readonly property int cell: width < 620 ? 74 : 104
    readonly property bool graphics: Processes.hasGraphics && width > 560
    function end(force) {
        if (chosen !== "")
            Processes.end(chosen, force)
    }
    Connections {
        target: Processes
        function onRefused(name) { denied.open() }
    }
    Row {
        id: bar
        x: 18
        y: 14
        width: parent.width - 36
        spacing: 9
        Field { id: find; width: Math.min(300, parent.width - keys.width - 9); icon: "ui:search"; hint: qsTr("Name, number or command"); clearable: true; onEdited: t => Processes.filter = t; Component.onDestruction: Processes.filter = "" }
        Item { width: Math.max(0, parent.width - find.width - keys.width - 18); height: 1 }
        Row {
            id: keys
            spacing: 9
            Btn { icon: "ui:plus"; text: qsTr("New"); tip: qsTr("Start a program by its command"); onClicked: { line.text = ""; start.open(); line.take() } }
            Btn { icon: "ui:stop"; text: qsTr("End"); enabled: root.chosen !== ""; onClicked: root.end(false) }
            Btn { id: more; icon: "ui:more"; tip: qsTr("View"); onClicked: menu.openUnder(more, [
                { text: qsTr("Programs with their helpers"), checked: !Processes.everything, action: () => Processes.everything = false },
                { text: qsTr("Every process by itself"), checked: Processes.everything, action: () => Processes.everything = true }]) }
        }
    }
    // Column heads
    component Head: Tap {
        id: head
        property string sort
        property string text
        property string sum
        property bool lead: false
        readonly property bool on: Processes.sort === sort
        width: root.cell
        height: 52
        label: text
        onClicked: {
            if (on)
                Processes.down = !Processes.down
            else {
                Processes.down = sort !== "name"
                Processes.sort = sort
            }
        }
        Rectangle { anchors { fill: parent; margins: 1 } radius: Theme.radiusS; color: head.hovered ? Theme.cardHover : "transparent" }
        Column {
            anchors { left: head.lead ? parent.left : undefined; leftMargin: 14; right: head.lead ? undefined : parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
            Txt { visible: head.sum !== ""; anchors.right: parent.right; text: head.sum; px: Theme.fontSize + 3; font.weight: Font.Medium; font.features: { "tnum": 1 } }
            Row {
                spacing: 4
                anchors.right: head.lead ? undefined : parent.right
                Icon { visible: head.on; name: Processes.down ? "ui:chevron-down" : "ui:chevron-up"; size: 12; color: Theme.accent; anchors.verticalCenter: parent.verticalCenter }
                Txt { text: head.text; dim: !head.on; px: Theme.fontSize - 1; font.weight: Font.Medium }
            }
        }
    }
    Row {
        id: heads
        anchors { top: bar.bottom; topMargin: 10; left: parent.left; leftMargin: 12; right: parent.right; rightMargin: 14 }
        Head { lead: true; sort: "name"; text: qsTr("Name"); width: heads.width - root.cell * (root.graphics ? 4 : 3) }
        Head { sort: "cpu"; text: qsTr("Processor"); sum: Math.round(Meter.cpu * 100) + " %" }
        Head { sort: "memory"; text: qsTr("Memory"); sum: Math.round(Meter.memory * 100) + " %" }
        Head { sort: "disk"; text: qsTr("Disk"); sum: qsTr("%1/s").arg(Drives.size(Meter.disk)) }
        Head { visible: root.graphics; sort: "gpu"; text: qsTr("Graphics"); sum: " " }
    }
    Rectangle { anchors { top: heads.bottom; left: heads.left; right: heads.right } height: 1; color: Theme.line }
    ListView {
        id: list
        anchors { top: heads.bottom; topMargin: 1; left: heads.left; right: heads.right; bottom: parent.bottom; bottomMargin: 6 }
        model: Processes
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        pixelAligned: true
        reuseItems: true
        focus: true
        Keys.onDeletePressed: root.end(false)
        Wheel { view: list }
        ScrollMark { parent: list; view: list; anchors.rightMargin: -10 }
        component Value: Item {
            id: value
            property real part: 0 // 0 to 1: how strong the tint is
            property string text
            width: root.cell
            height: parent.height
            Rectangle { anchors { fill: parent; leftMargin: 1; topMargin: 1 } color: Theme.accent; opacity: value.part <= 0 ? 0.03 : 0.05 + Math.min(1, value.part) * 0.45 }
            Txt { anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter } text: value.text; font.features: { "tnum": 1 } }
        }
        delegate: Item {
            id: row
            required property int index
            required property var model
            readonly property bool on: root.chosen === model.key
            width: list.width
            height: model.section ? 40 : 38
            Txt { visible: row.model.section; anchors { left: parent.left; leftMargin: 14; bottom: parent.bottom; bottomMargin: 7 } text: row.model.section ? row.model.name + "  (" + row.model.parts + ")" : ""; dim: true; strong: true; px: Theme.fontSize - 1 }
            Item {
                anchors.fill: parent
                visible: !row.model.section
                Rectangle { anchors { fill: parent; topMargin: 1 } radius: Theme.radiusS; color: row.on ? Theme.alpha(Theme.accent, 0.20) : area.containsMouse ? Theme.card : "transparent" }
                MouseArea {
                    id: area
                    anchors.fill: parent
                    hoverEnabled: true
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    onPressed: { root.chosen = row.model.key; root.chosenName = row.model.name; list.forceActiveFocus() }
                    onDoubleClicked: if (row.model.parts > 1) Processes.toggle(row.model.key)
                    onClicked: mouse => {
                        if (mouse.button !== Qt.RightButton)
                            return
                        const key = row.model.key, name = row.model.name
                        const facts = Processes.details(key)
                        menu.openAt(area, mouse.x, mouse.y, [
                            { text: qsTr("End"), icon: "ui:stop", action: () => Processes.end(key) },
                            { text: qsTr("End at once"), icon: "ui:bolt", danger: true, action: () => Processes.end(key, true) },
                            { separator: true },
                            { text: qsTr("More processor time"), icon: "ui:arrow-up", enabled: !!facts.mine, action: () => Processes.setPriority(key, 0) },
                            { text: qsTr("Less processor time"), icon: "ui:arrow-down", enabled: !!facts.mine, action: () => Processes.setPriority(key, 10) },
                            { separator: true },
                            { text: qsTr("Show its file"), icon: "ui:folder-open", enabled: !!facts.file, action: () => Apps.run(["maxos-files", "--select", facts.file]) },
                            { text: qsTr("Search the web for it"), icon: "ui:globe", action: () => Apps.open("https://duckduckgo.com/?q=" + encodeURIComponent(name + " linux process")) },
                            { text: qsTr("Details"), icon: "ui:info", action: () => { info.facts = Processes.details(key); info.name = name; info.open() } },
                        ])
                    }
                }
                Tap {
                    id: opener
                    visible: row.model.parts > 1
                    x: 4
                    width: 26
                    height: parent.height
                    focusable: false
                    label: qsTr("Show its parts")
                    onClicked: Processes.toggle(row.model.key)
                    Icon { anchors.centerIn: parent; name: row.model.open ? "ui:chevron-down" : "ui:chevron-right"; size: 14; color: Theme.textDim }
                }
                Icon { id: icon; visible: row.model.level === 0; x: 32; anchors.verticalCenter: parent.verticalCenter; name: row.model.icon; fallback: "ui:package"; size: 21; color: Theme.textDim }
                Txt {
                    x: row.model.level ? 64 : 63
                    anchors.verticalCenter: parent.verticalCenter
                    width: list.width - root.cell * (root.graphics ? 4 : 3) - x - 10
                    text: row.model.name + (row.model.parts > 1 ? "  (" + row.model.parts + ")" : "") + (row.model.status ? "  ·  " + row.model.status : "") + (Processes.everything || row.model.level ? "   " + row.model.pid : "")
                }
                Row {
                    anchors.right: parent.right
                    height: parent.height
                    Value { part: row.model.cpu * 2.5; text: (row.model.cpu * 100).toFixed(1) + " %" }
                    Value { part: row.model.memory / 2.5e9; text: row.model.memoryText }
                    Value { part: row.model.disk / 60e6; text: row.model.diskText }
                    Value { visible: root.graphics; part: row.model.gpu; text: (row.model.gpu * 100).toFixed(1) + " %" }
                }
            }
        }
    }
    Menu { id: menu }
    Ask {
        id: start
        icon: "ui:play"
        title: qsTr("Start a program")
        accept: qsTr("Start")
        ready: line.text !== ""
        onAccepted: if (!Apps.runLine(line.text)) wrong.open()
        Field { id: line; width: parent.width; hint: qsTr("Command, app or file"); onAccepted: start.agree() }
    }
    Ask { id: wrong; icon: "ui:warning"; title: qsTr("Nothing with this name"); text: qsTr("“%1” is not a program, a file or an address.").arg(line.text); cancel: "" }
    Ask {
        id: denied
        icon: "ui:lock"
        title: qsTr("This belongs to the system")
        text: qsTr("“%1” runs with administrator rights. Ending it can stop parts of MaxOS until the next start.").arg(root.chosenName)
        accept: qsTr("End it anyway")
        danger: true
        onAccepted: Apps.run(["pkexec", "kill", String(Processes.details(root.chosen).pid ?? 0)])
    }
    Ask {
        id: info
        property var facts: ({})
        property string name
        icon: "ui:info"
        title: name
        cancel: ""
        accept: qsTr("Close")
        cardWidth: 560
        Repeater {
            model: [[qsTr("Process number"), info.facts.pid], [qsTr("Belongs to"), info.facts.user], [qsTr("File"), info.facts.file || qsTr("Not visible to you")], [qsTr("Command"), info.facts.command], [qsTr("Threads"), info.facts.threads]]
            Row {
                required property var modelData
                width: parent.width
                Txt { width: 150; text: parent.modelData[0]; dim: true }
                Txt { width: parent.width - 150; text: String(parent.modelData[1] ?? ""); wrapMode: Text.WrapAnywhere; maximumLineCount: 5 }
            }
        }
    }
}
