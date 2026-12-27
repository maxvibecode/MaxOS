import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Accessibility")
    readonly property var options: (Prefs.revision, Prefs.get("keyboard.options", []))
    SetGroup {
        title: qsTr("Seeing")
        SetBar { look: "fonts.size"; def: 13; from: 10; to: 22; icon: "ui:text"; title: qsTr("Text size"); low: "A"; high: "A" }
        SetSegments { look: "cursor.size"; def: 24; icon: "ui:cursor"; title: qsTr("Pointer size"); options: [{ value: 24, text: qsTr("Normal") }, { value: 32, text: qsTr("Large") }, { value: 48, text: qsTr("Larger") }, { value: 64, text: qsTr("Huge") }] }
        Line {
            icon: "ui:eye"
            title: qsTr("High contrast")
            note: qsTr("Black and white with clear edges, without glass")
            Btn { text: qsTr("Use it"); onClicked: { for (const t of Theme.available()) if (t.builtin && t.name === "High contrast") Theme.apply(t.path) } }
        }
        SetSwitch { icon: "ui:sparkles"; title: qsTr("Less transparency"); note: qsTr("Solid panels and windows"); on: Setup.read("glass.blur", "", "auto") === "off"; onToggled: v => Theme.set("glass.blur", v ? "off" : "auto") }
        SetSwitch { look: "animations.enabled"; def: true; invert: true; icon: "ui:play"; title: qsTr("Less motion") }
        Line { icon: "ui:zoom-in"; title: qsTr("Magnifier"); note: !Shortcuts.on ? qsTr("Its shortcuts are switched off") : qsTr("%1 turns it on and off, %2 and %3 change the size").arg(Shortcuts.shownFor("zoomoff")).arg(Shortcuts.shownFor("zoomin")).arg(Shortcuts.shownFor("zoomout")); KeyCaps { anchors.verticalCenter: parent.verticalCenter; keys: Shortcuts.shownFor("zoomoff") } }
        SetPart { app: "orca"; program: "orca"; command: ["orca", "--replace"]; open: qsTr("Start"); icon: "ui:volume-3"; title: qsTr("Screen reader"); about: qsTr("Orca reads aloud what is on the screen.") }
    }
    SetGroup {
        title: qsTr("Typing")
        SetSwitch { pref: "accessibility.keyboard"; icon: "ui:keyboard"; title: qsTr("Keyboard on the screen"); note: qsTr("Type with the mouse or a finger") }
        SetSwitch { icon: "ui:keyboard"; title: qsTr("Sticky keys"); note: qsTr("Press Shift, Ctrl or Alt first and the other key after it, instead of both together. Twice keeps it pressed"); on: root.options.includes("maxos:sticky"); onToggled: v => Prefs.set("keyboard.options", root.options.filter(o => o !== "maxos:sticky").concat(v ? ["maxos:sticky"] : [])) }
        SetBar { pref: "keyboard.delay"; def: 400; from: 150; to: 1000; step: 25; icon: "ui:clock"; title: qsTr("Wait before a key repeats"); low: qsTr("Short"); high: qsTr("Long") }
    }
    SetGroup {
        title: qsTr("Pointing")
        SetSwitch { pref: "windows.focusFollowsMouse"; icon: "ui:cursor"; title: qsTr("Use the window below the pointer"); note: qsTr("Type into a window without clicking it first") }
        SetBar { pref: "mouse.doubleClick"; def: 400; from: 200; to: 900; step: 20; icon: "ui:mouse"; title: qsTr("Time for a double-click"); low: qsTr("Short"); high: qsTr("Long") }
        SetLink { page: "mouse"; icon: "ui:mouse"; title: qsTr("Mouse and touchpad") }
    }
}
