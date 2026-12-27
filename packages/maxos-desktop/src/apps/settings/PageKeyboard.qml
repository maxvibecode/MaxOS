import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Keyboard")
    readonly property var layouts: (Prefs.revision, Prefs.get("keyboard.layouts", ["us"]))
    readonly property var options: (Prefs.revision, Prefs.get("keyboard.options", []))
    property var known: []
    function option(prefix, value) { Prefs.set("keyboard.options", options.filter(o => !o.startsWith(prefix)).concat(value ? [value] : [])) }
    function optionOf(prefix) { return options.find(o => o.startsWith(prefix)) ?? "" }
    SetGroup {
        title: qsTr("Layouts")
        note: root.layouts.length < 2 ? "" : Shortcuts.shownFor("layout") ? qsTr("%1 switches between them. The taskbar shows the current one.").arg(Shortcuts.shownFor("layout")) : qsTr("The taskbar shows the current one.")
        Repeater {
            model: root.layouts
            Line {
                id: row
                required property string modelData
                required property int index
                icon: "ui:keyboard"
                title: Region.keyboardName(modelData)
                note: index === 0 ? qsTr("Used first") : ""
                Btn { visible: row.index > 0; kind: "subtle"; icon: "ui:arrow-up"; tip: qsTr("Move up"); onClicked: { const l = [...root.layouts]; l.splice(row.index - 1, 0, l.splice(row.index, 1)[0]); Prefs.set("keyboard.layouts", l) } }
                Btn { kind: "subtle"; icon: "ui:trash"; tip: qsTr("Remove"); enabled: root.layouts.length > 1; onClicked: Prefs.set("keyboard.layouts", root.layouts.filter((_, i) => i !== row.index)) }
            }
        }
        Line { icon: "ui:plus"; title: qsTr("Add a layout"); Btn { text: qsTr("Add…"); enabled: root.layouts.length < 4; onClicked: { root.known = Region.keyboards(); add.open() } } }
        SetSwitch { pref: "keyboard.layoutPerWindow"; visible: root.layouts.length > 1; height: visible ? implicitHeight : 0; icon: "ui:windows"; title: qsTr("Every window remembers its layout") }
    }
    SetGroup {
        title: qsTr("Typing")
        SetBar { pref: "keyboard.delay"; def: 400; from: 150; to: 1000; step: 25; icon: "ui:clock"; title: qsTr("Wait before a key repeats"); low: qsTr("Short"); high: qsTr("Long") }
        SetBar { pref: "keyboard.rate"; def: 30; from: 5; to: 60; icon: "ui:gauge"; title: qsTr("Repeat speed"); low: qsTr("Slow"); high: qsTr("Fast") }
        Line { icon: "ui:text"; title: qsTr("Try it"); Field { width: 250; anchors.verticalCenter: parent.verticalCenter; hint: qsTr("Hold a key down here") } }
        SetSwitch { pref: "keyboard.numlock"; def: true; icon: "ui:calculator"; title: qsTr("Number keys on at sign-in") }
    }
    SetGroup {
        title: qsTr("Special keys")
        SetChoice {
            icon: "ui:keyboard"
            title: qsTr("Caps Lock")
            room: 250
            value: root.optionOf("caps:")
            options: [{ value: "", text: qsTr("Capital letters") }, { value: "caps:escape", text: qsTr("Works as Escape") }, { value: "caps:ctrl_modifier", text: qsTr("Works as Ctrl") }, { value: "caps:backspace", text: qsTr("Works as Backspace") }, { value: "caps:none", text: qsTr("Does nothing") }]
            onChosen: v => root.option("caps:", v)
        }
        SetChoice {
            icon: "ui:keyboard"
            title: qsTr("Key for accents and symbols")
            note: qsTr("Press it, then two keys: ' and e make é")
            room: 250
            value: root.optionOf("compose:")
            options: [{ value: "", text: qsTr("None") }, { value: "compose:ralt", text: qsTr("Right Alt") }, { value: "compose:rctrl", text: qsTr("Right Ctrl") }, { value: "compose:menu", text: qsTr("Menu") }, { value: "compose:ins", text: qsTr("Insert") }]
            onChosen: v => root.option("compose:", v)
        }
        SetSwitch { icon: "ui:accessibility"; title: qsTr("Swap Alt and Win"); note: qsTr("For Apple keyboards"); on: root.options.includes("altwin:swap_alt_win"); onToggled: v => root.option("altwin:", v ? "altwin:swap_alt_win" : "") }
        SetLink { page: "shortcuts"; icon: "ui:keyboard"; title: qsTr("Shortcuts"); note: qsTr("See and change all key combinations") }
    }
    Ask {
        id: add
        icon: "ui:keyboard"
        title: qsTr("Add a keyboard layout")
        accept: qsTr("Add")
        ready: layouts_.pick !== ""
        onOpened: layouts_.start()
        onAccepted: Prefs.set("keyboard.layouts", root.layouts.concat([layouts_.pick]))
        PickList { id: layouts_; hint: qsTr("Language or country"); all: root.known.filter(k => !root.layouts.includes(k.value)); onTaken: add.agree() }
    }
}
