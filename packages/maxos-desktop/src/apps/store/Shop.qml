pragma Singleton
import QtQuick
import MaxOS

// What the App Store knows and does: the page that is open, and the work in progress.
// Everything about apps comes from the "app" command, the same that people use in the terminal.
Item {
    id: root
    property string page: "front" // front, kind:NAME, search:WORDS, installed, updates
    property var app: null // the app that is shown in front of the page
    property string wanted: "" // an installed app that somebody wants to remove
    readonly property var kinds: [
        { id: "games", icon: "ui:gamepad", name: qsTr("Games") },
        { id: "internet", icon: "ui:globe", name: qsTr("Internet") },
        { id: "office", icon: "ui:file", name: qsTr("Office") },
        { id: "pictures", icon: "ui:image", name: qsTr("Pictures") },
        { id: "media", icon: "ui:music", name: qsTr("Music and video") },
        { id: "learn", icon: "ui:book", name: qsTr("Learning") },
        { id: "develop", icon: "ui:code", name: qsTr("Development") },
        { id: "tools", icon: "ui:wrench", name: qsTr("Tools") }]
    readonly property var origins: ({ system: "MaxOS", flatpak: "Flathub", appimage: "AppImage", windows: "Windows" })

    function go(where) { app = null; page = where }
    function look(what) { app = what }
    function key(what) { return what ? what.source + ":" + what.id : "" }

    // --- Sizes in words
    function size(bytes) {
        if (!bytes)
            return ""
        const units = ["KB", "MB", "GB"]
        let n = bytes / 1000, u = 0
        while (n >= 999.5 && u < 2) { n /= 1000; u++ }
        return Number(n).toLocaleString(Qt.locale(), "f", n < 10 && u > 0 ? 1 : 0) + " " + units[u]
    }

    // --- What is installed. The catalog says how it was when it was asked; later changes are here.
    property var changed: ({})
    function here(what) {
        const now = changed[key(what)]
        return now !== undefined ? now : what?.installed === true
    }
    function open(what) { Apps.run(["app", "open", what.id]) }

    // --- Work, one thing after the other
    property var now: null // { verb, app, key }
    property real part: -1
    property string step: ""
    property var waiting: []
    property var trouble: ({}) // what went wrong, by app
    property bool hidden: false // the window was closed while there was work
    signal done(string verb, var app, string problem)

    function state(what) {
        const k = key(what)
        return now && now.key === k ? now.verb : waiting.some(w => w.key === k) ? "waiting" : here(what) ? "here" : ""
    }
    function add(verb, what) {
        const k = key(what)
        if (state(what) === "waiting" || now?.key === k)
            return
        const left = Object.assign({}, trouble)
        delete left[k]
        trouble = left
        waiting = waiting.concat([{ verb: verb, app: what, key: k }])
        next()
    }
    function forget(what) { waiting = waiting.filter(w => w.key !== key(what)) }
    function next() {
        if (now || waiting.length === 0)
            return
        now = waiting[0]
        waiting = waiting.slice(1)
        part = -1
        step = now.verb === "remove" ? qsTr("Removing") : qsTr("Preparing")
        const a = now.app
        const from = ["--json", "--from", a.source]
        worker.problem = ""
        worker.run(now.verb === "remove" ? ["app", "remove", ...from, a.id]
            : now.verb === "update" ? ["app", "update", "--json", ...(a.id === "*" ? [] : [a.id])]
            : a.file ? ["app", "install", "--json", a.file] : ["app", "install", ...from, a.id])
    }
    // Flathub's own messages are not for people, so the steps have words of their own
    readonly property var words: ({ "Looking up what is needed": qsTr("Looking up what is needed"), "Downloading and installing": qsTr("Downloading and installing"), "Removing": qsTr("Removing") })
    Job {
        id: worker
        property string problem
        onLine: text => {
            let said
            try { said = JSON.parse(text) } catch (e) { return }
            if (said.error)
                problem = said.error
            else if (said.trouble?.length)
                problem = said.trouble.join("\n")
            else if (said.part !== undefined) {
                root.part = said.part
                root.step = root.words[said.text] ?? said.text
            }
        }
        onFinished: (code, output, error) => {
            const was = root.now, good = code === 0 && problem === ""
            root.now = null
            if (good && was.verb !== "update")
                root.changed = Object.assign({}, root.changed, { [was.key]: was.verb === "install" })
            if (!good)
                root.trouble = Object.assign({}, root.trouble, { [was.key]: problem || error.trim() || qsTr("This did not work. Try again later.") })
            root.done(was.verb, was.app, good ? "" : root.trouble[was.key])
            if (was.verb === "update" || root.updates !== null)
                root.check()
            root.next()
            if (root.hidden && (was.verb === "install" || !good))
                Apps.run(["notify-send", "-a", qsTr("App Store"), "-i", "org.maxos.Store", good ? qsTr("%1 is installed").arg(was.app.name) : qsTr("%1 could not be installed").arg(was.app.name), good ? qsTr("You find it in the Start menu.") : root.trouble[was.key]])
            if (root.hidden && !root.now)
                Qt.quit()
        }
    }

    // --- Updates
    property var updates: null // null while nobody has looked yet
    readonly property bool checking: checker.running
    readonly property int fresh: (updates ?? []).length
    function check() { if (!checker.running) checker.run(["app", "list", "--updates", "--json"]) }
    Job { id: checker; onFinished: (code, output) => { try { root.updates = JSON.parse(output) } catch (e) { root.updates = root.updates ?? [] } } }
}
