import QtQuick
import MaxOS

// The apps of one kind, or what a search has found
Scroll {
    id: root
    readonly property string word: Shop.page.startsWith("search:") ? Shop.page.slice(7) : ""
    readonly property string kind: Shop.page.startsWith("kind:") ? Shop.page.slice(5) : ""
    readonly property var names: ({ popular: qsTr("Popular"), trending: qsTr("On the rise"), new: qsTr("New") })
    property var found: null // { apps, system, windows, note, trouble }
    property string problem
    readonly property bool empty: found !== null && !found.more && !found.apps.length && !found.system.length && !found.windows.length
    readonly property int edge: width > 700 ? 32 : 16
    // Only Windows has a program of exactly this name: it comes before the apps that merely mention it
    readonly property bool windowsFirst: {
        const plain = s => (s ?? "").toLowerCase().replace(/[\s._-]/g, "")
        return word !== "" && (found?.windows.length ?? 0) > 0 && plain(found.windows[0].name) === plain(word) && !found.apps.some(a => plain(a.name) === plain(word))
    }
    function load() {
        problem = ""
        found = null
        contentY = 0
        loader.stop()
        if (word !== "")
            loader.run(["app", "search", "--json", word])
        else if (kind !== "")
            loader.run(["app", "browse", kind])
    }
    readonly property string what: Shop.page
    onWhatChanged: if (word !== "" || kind !== "") Qt.callLater(load)
    Job {
        id: loader
        // A search answers more than once: whenever a source has something, and then with one entry per app
        onLine: text => {
            let got
            try { got = JSON.parse(text) } catch (e) { return }
            if (got.error === undefined)
                root.found = Array.isArray(got) ? { apps: got, system: [], windows: [], note: "", trouble: [] } : got
        }
        onFinished: (code, output, error) => {
            if (code === 0) {
                if (root.empty && root.found.trouble?.length)
                    root.problem = root.found.trouble[0]
            } else {
                root.problem = error.trim() || qsTr("Try again later.")
            }
        }
    }
    StoreTrouble { width: parent.width; height: visible ? root.height : 0; visible: root.problem !== ""; text: root.problem; onAgain: root.load() }
    StoreTrouble { width: parent.width; height: visible ? root.height : 0; visible: root.empty && root.problem === ""; icon: "ui:search"; title: qsTr("Nothing found for “%1”").arg(root.word); text: qsTr("Try fewer or other words, for example what the app is for: photos, chat, notes."); retry: false }
    Item {
        visible: root.problem === "" && !root.empty
        width: parent.width
        height: column.y + column.implicitHeight + 34
        Txt { id: heading; x: root.edge; y: 26; width: parent.width - root.edge * 2; text: root.word !== "" ? qsTr("Results for “%1”").arg(root.word) : root.names[root.kind] ?? Shop.kinds.find(k => k.id === root.kind)?.name ?? ""; px: Theme.fontSize + 14; strong: true }
        Column {
            id: column
            x: root.edge
            y: heading.y + heading.height + 20
            width: parent.width - root.edge * 2
            spacing: 30
            Rectangle {
                visible: (root.found?.note ?? "") !== ""
                width: parent.width
                height: words.implicitHeight + 24
                radius: Theme.radius
                color: Theme.alpha(Theme.accent, 0.13)
                border { width: 1; color: Theme.alpha(Theme.accent, 0.35) }
                Icon { id: hint; x: 16; anchors.verticalCenter: parent.verticalCenter; name: "ui:sparkles"; size: 19; color: Theme.accent }
                Txt { id: words; anchors { left: hint.right; leftMargin: 13; right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter } text: (root.found?.note ?? "") + " " + qsTr("These do the same kind of work."); wrapMode: Text.WordWrap; elide: Text.ElideNone }
            }
            StoreGrid { visible: root.windowsFirst; title: qsTr("Windows programs"); note: qsTr("They run in the Windows layer."); apps: root.windowsFirst ? root.found.windows : [] }
            StoreGrid { title: root.windowsFirst && root.found.apps.length > 0 ? qsTr("Similar apps") : ""; apps: root.found?.apps ?? null; rows: root.found ? 0 : 4 }
            StoreGrid { visible: root.found !== null && root.found.windows.length > 0 && !root.windowsFirst; title: qsTr("Windows programs"); note: qsTr("They run in the Windows layer. If there is a version above, take that one."); apps: root.found?.windows ?? [] }
            StoreGrid { visible: root.found !== null && root.found.system.length > 0; title: qsTr("Tools and extras for MaxOS"); note: qsTr("From Debian. Many of these are for the terminal or belong to another app."); apps: root.found?.system ?? [] }
            Row {
                visible: root.found?.more ?? false
                spacing: 11
                Busy { size: 18 }
                Txt { anchors.verticalCenter: parent.verticalCenter; dim: true; text: qsTr("Still looking in other places") }
            }
            Txt { visible: root.found !== null && root.found.trouble.length > 0; width: parent.width; text: (root.found?.trouble ?? []).join("\n"); dim: true; wrapMode: Text.WordWrap; elide: Text.ElideNone }
        }
    }
}
