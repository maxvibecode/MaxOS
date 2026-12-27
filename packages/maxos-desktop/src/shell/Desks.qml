pragma Singleton
import QtQuick
import MaxOS

// The list of virtual desktops lives in the settings; the window manager follows it
QtObject {
    readonly property var names: (Prefs.revision, Prefs.get("desktops", [qsTr("Desktop 1"), qsTr("Desktop 2"), qsTr("Desktop 3"), qsTr("Desktop 4")]))
    function add() {
        let n = names.length + 1
        while (names.includes(qsTr("Desktop %1").arg(n)))
            n++
        if (names.length < 12)
            Prefs.set("desktops", [...names, qsTr("Desktop %1").arg(n)])
    }
    function remove(index) {
        if (names.length < 2)
            return
        const to = Math.max(0, index - 1)
        for (const w of Windows.list)
            if (w.workspace === index)
                w.moveTo(to === index ? 1 : to)
        if (Workspaces.current === index)
            Workspaces.activate(to === index ? 1 : to)
        Prefs.set("desktops", names.filter((_, i) => i !== index))
    }
    function rename(index, name) { Prefs.set("desktops", names.map((n, i) => i === index ? name : n)) }
}
