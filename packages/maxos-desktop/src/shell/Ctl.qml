pragma Singleton
import QtQuick
import MaxOS

// What is open in the shell right now
QtObject {
    id: root
    property string open: ""
    property var screen: Screens.first
    property string page: "" // which part of a flyout
    property var menu: null // entries of the open context menu
    property point menuAt: Qt.point(0, 0)
    property bool menuUp: true
    property var note: null
    property bool typing: false // somebody tapped into a text field of a computer without a keyboard
    // The display that something was open on has been unplugged
    property Connections displays: Connections {
        target: Screens
        function onChanged() {
            for (const s of Screens.list)
                if (s === root.screen)
                    return
            root.close()
            root.screen = Qt.binding(() => Screens.first)
        }
    }
    readonly property int bar: Theme.barSize + (Theme.barFloating ? 8 : 0) // a hidden taskbar comes back with them

    function show(name, where, part) {
        menu = null
        page = part ?? ""
        if (where)
            screen = where
        open = name
    }
    function toggle(name, where, part) {
        if (open === name && (!where || where === screen))
            close()
        else
            show(name, where, part)
    }
    function close() {
        open = ""
        menu = null
    }
    // Entries: { text, icon, action, enabled, checked, separator, children, danger }
    function showMenu(entries, at, where, up) {
        screen = where ?? screen
        menuAt = at
        menuUp = up ?? false
        menu = entries.filter(e => e)
    }
    function settings(page) {
        close()
        Apps.run(page ? ["maxos-settings", page] : ["maxos-settings"])
    }
    function play(sound) {
        if (Theme.soundTheme !== "" && Prefs.get("sounds.on", true))
            Sounds.play(sound)
    }
}
