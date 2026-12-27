import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Shortcuts")
    note: qsTr("Click a shortcut and press the new keys. They are part of your theme, so they come along when you share it.")
    heading: Btn { icon: "ui:undo"; text: qsTr("Reset all"); onClicked: reset.open() }
    readonly property var list: Shortcuts.list.filter(s => find.text === "" || (s.title + " " + s.shown).toLowerCase().includes(find.text.toLowerCase()))
    readonly property var kinds: [...new Set(list.filter(s => !s.custom).map(s => s.group))]
    SetGroup {
        SetSwitch {
            readonly property string way: (Shortcuts.on, Shortcuts.shownFor("power"))
            pref: "keyboard.shortcuts"
            def: true
            icon: "ui:keyboard"
            title: qsTr("Use shortcuts")
            note: way ? qsTr("Without them, only %1 and special keys such as the volume keys still work").arg(way) : qsTr("Without them, only special keys such as the volume keys still work")
        }
    }
    Field { id: find; width: Math.min(360, parent.width); icon: "ui:search"; hint: qsTr("Find a shortcut"); clearable: true }
    component Keys_: Tap {
        id: keys
        property var entry
        width: Math.max(110, caps.implicitWidth + 20)
        height: 34
        enabled: !entry.fixed
        label: entry.shown
        tip: entry.fixed ? qsTr("This one cannot be changed") : qsTr("Change")
        onClicked: { grab.entry = keys.entry; grab.keys = ""; grab.open(); grab.take() }
        Rectangle { anchors.fill: parent; radius: Theme.radiusM; color: keys.hovered && !keys.entry.fixed ? Theme.cardHover : "transparent" }
        KeyCaps { id: caps; anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter } keys: keys.entry.shown }
        Txt { visible: !keys.entry.shown; anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter } text: qsTr("None"); dim: true }
    }
    SetGroup {
        title: qsTr("Your own")
        note: qsTr("Start any app or command with a key combination.")
        Repeater {
            model: root.list.filter(s => s.custom)
            Line {
                id: own
                required property var modelData
                required property int index
                icon: "ui:star"
                title: modelData.title
                note: modelData.command
                usable: modelData.works
                Keys_ { entry: own.modelData }
                Btn { kind: "subtle"; icon: "ui:trash"; tip: qsTr("Remove"); onClicked: Shortcuts.removeCustom(own.index) }
            }
        }
        Line { icon: "ui:plus"; title: qsTr("Add your own"); usable: Shortcuts.on; Btn { text: qsTr("Add…"); onClicked: { what.text = ""; command.text = ""; fresh.keys = ""; fresh.open(); what.take() } } }
    }
    Repeater {
        model: root.kinds
        SetGroup {
            id: group
            required property string modelData
            title: modelData
            Repeater {
                model: root.list.filter(s => !s.custom && s.group === group.modelData)
                Line {
                    id: row
                    required property var modelData
                    title: modelData.title
                    usable: modelData.works
                    implicitHeight: 46
                    Btn { visible: row.modelData.changed; kind: "subtle"; implicitHeight: 32; icon: "ui:undo"; tip: qsTr("Back to the original"); onClicked: Shortcuts.reset(row.modelData.id) }
                    Keys_ { entry: row.modelData }
                }
            }
        }
    }
    component Catcher: Rectangle {
        id: catcher
        property string keys
        property bool on: false
        width: parent.width
        height: 84
        radius: Theme.radiusM
        color: Theme.field
        border { width: activeFocus ? 2 : 1; color: activeFocus ? Theme.accent : Theme.line }
        KeyGrab { active: catcher.activeFocus && catcher.on }
        KeyCaps { anchors.centerIn: parent; keys: Shortcuts.shown(catcher.keys); px: Theme.fontSize + 2 }
        Txt { visible: catcher.keys === ""; anchors.centerIn: parent; dim: true; text: catcher.activeFocus ? qsTr("Press the keys now…") : qsTr("Click here, then press the keys") }
        MouseArea { anchors.fill: parent; onClicked: catcher.forceActiveFocus() }
        Keys.onPressed: event => {
            event.accepted = true
            if (event.key === Qt.Key_Escape && event.modifiers === Qt.NoModifier) {
                catcher.focus = false
                event.accepted = false
                return
            }
            const k = Shortcuts.fromKey(event.key, event.modifiers, event.text)
            if (k !== "")
                catcher.keys = k
        }
    }
    Ask {
        id: grab
        property var entry: null
        property alias keys: catcher.keys
        readonly property string taken: entry && keys !== "" ? Shortcuts.usedBy(keys, entry.id) : ""
        function take() { catcher.forceActiveFocus() }
        title: entry ? entry.title : ""
        accept: taken ? qsTr("Use it here instead") : qsTr("Save")
        other: entry && entry.shown ? qsTr("Remove") : ""
        ready: keys !== ""
        onAccepted: Shortcuts.set(entry.id, keys)
        onOtherChosen: Shortcuts.set(entry.id, "")
        Catcher { id: catcher; on: grab.shown }
        Txt { width: parent.width; visible: grab.taken !== ""; color: Theme.warn; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: qsTr("These keys belong to “%1” now. It will lose them.").arg(grab.taken) }
    }
    Ask {
        id: fresh
        property alias keys: catcher2.keys
        icon: "ui:star"
        title: qsTr("Your own shortcut")
        accept: qsTr("Add")
        ready: what.text !== "" && command.text !== "" && keys !== ""
        onAccepted: Shortcuts.addCustom(what.text, command.text, keys)
        Field { id: what; width: parent.width; hint: qsTr("Name") }
        Field { id: command; width: parent.width; hint: qsTr("App or command, for example firefox") }
        Catcher { id: catcher2; on: fresh.shown }
    }
    Ask { id: reset; icon: "ui:undo"; title: qsTr("Reset all shortcuts?"); text: qsTr("All keys you changed go back to the original ones. Your own shortcuts are removed."); accept: qsTr("Reset"); danger: true; onAccepted: Shortcuts.resetAll() }
}
