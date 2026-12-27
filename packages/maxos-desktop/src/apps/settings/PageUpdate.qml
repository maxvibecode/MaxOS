import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Updates")
    note: qsTr("MaxOS keeps itself, its drivers and your apps up to date. You don't have to do anything here.")

    // What maxos-update knows, and what it is doing right now
    property var info: ({})
    readonly property var now: Updates.state
    readonly property var config: info.config ?? {}
    readonly property string stage: now.stage ?? info.stage ?? "idle"
    readonly property bool works: ["looking", "downloading", "preparing"].includes(stage)
    readonly property string waiting: now.waiting ?? ""
    readonly property string problem: now.problem ?? ""
    readonly property var updates: merged(info.updates ?? [])
    readonly property var leftOut: info.left_out ?? []
    readonly property string restart: stage === "ready" ? "update" : info.restart ? "done" : ""
    readonly property bool known: info.stage !== undefined
    property bool security: false // which history is shown

    function read(output) { try { info = JSON.parse(output) } catch (e) {} }
    function set(name, value) {
        info = Object.assign({}, info, { config: Object.assign({}, config, { [name]: String(value) }) })
        change.run(["update-set", name, String(value)])
    }
    function date(seconds) { return new Date(seconds * 1000).toLocaleDateString(Qt.locale(), "d MMMM") }
    function hour(h) { return new Date(2000, 0, 1, h).toLocaleTimeString(Qt.locale(), Locale.ShortFormat) }
    // Several packages with one name for people are one line
    function merged(list) {
        const by = new Map()
        for (const p of list) {
            const known = by.get(p.title)
            if (known) {
                known.count++
                known.security = known.security || p.security
                known.fixes = known.fixes.concat(p.fixes ?? [])
            } else {
                by.set(p.title, { title: p.title || p.name, count: 1, steps: steps(p.old, p.new), security: p.security, fixes: p.fixes ?? [] })
            }
        }
        return [...by.values()].sort((a, b) => b.security - a.security || a.title.localeCompare(b.title))
    }
    function names(list) {
        const all = [...new Set(list.map(x => (x.title + " " + plain(x.new)).trim()))].sort()
        return all.length > 3 ? all.slice(0, 2).join(", ") + ", " + qsTr("%n more", "", all.length - 2) : all.join(", ")
    }
    // From which version to which. Parts of MaxOS with the same number differ by the day they were built.
    function steps(old, next) {
        const pair = plain(old) !== plain(next) ? [plain(old), plain(next)] : [built(old), built(next) || plain(next)]
        return pair[0] && pair[0] !== pair[1] ? pair[0] + "  →  " + pair[1] : pair[1]
    }
    function built(version) {
        const day = /\+maxos\d+\.(\d{4})(\d\d)(\d\d)/.exec(version ?? "")
        return day ? new Date(day[1], day[2] - 1, day[3]).toLocaleDateString(Qt.locale(), Locale.ShortFormat) : ""
    }
    // 1:7.3.8-1~bpo13+1 is 7.3.8 for people
    function plain(version) { return (version ?? "").replace(/^\d+:/, "").replace(/[-+~](?=[^-]*$).*$/, "").replace(/[+~].*$/, "") || (version ?? "") }
    function headline() {
        if (stage === "looking") return qsTr("Looking for updates")
        if (stage === "downloading") return qsTr("Downloading updates")
        if (stage === "preparing") return qsTr("Getting the update ready")
        if (restart === "update") return qsTr("An update is ready")
        if (restart === "done") return qsTr("Restart to finish")
        if (stage === "trial") return qsTr("The update is in place")
        if (waiting === "paused") return qsTr("Updates are paused")
        if (updates.length) return qsTr("%n update(s) waiting", "", updates.length)
        return qsTr("MaxOS is up to date")
    }
    function subline() {
        if (stage === "looking") return qsTr("For MaxOS, its drivers and your apps")
        if (stage === "downloading")
            return [now.bytes ? qsTr("%1 % of %2").arg(Math.round((now.part ?? 0) * 100)).arg(Drives.size(now.bytes)) : Math.round((now.part ?? 0) * 100) + " %", now.speed ? qsTr("%1 per second").arg(Drives.size(now.speed)) : ""].filter(x => x).join("  ·  ")
        if (stage === "preparing") return qsTr("In a copy of MaxOS, so you can go on working")
        if (restart === "update") return qsTr("The next restart puts it in place. That takes a few seconds.")
        if (stage === "trial") return qsTr("The version before is kept until everything has started well.")
        const why = {
            game: qsTr("They go on when the game is over."), metered: qsTr("They wait for a connection without a data limit."), battery: qsTr("They wait until the computer is plugged in."),
            hours: qsTr("They wait for the time you chose."), offline: qsTr("No internet connection. MaxOS tries again by itself."), paused: qsTr("Until %1").arg(date(config.Paused ?? 0))
        }[waiting]
        if (why) return why
        return now.checked > 0 ? qsTr("Last look: %1").arg(Finder.ago(new Date(now.checked * 1000))) : qsTr("MaxOS looks for updates soon.")
    }
    onStageChanged: if (known) again.restart()
    Component.onCompleted: Updates.follow = true
    Component.onDestruction: Updates.follow = false
    Timer { id: again; interval: 150; onTriggered: first.run() }

    // ------------------------------------------------------------ Where things stand
    SetGroup {
        Item {
            width: parent.width
            height: 112 + (root.works ? 26 : 0)
            Rectangle {
                id: disc
                x: 24
                y: 24
                width: 64
                height: 64
                radius: 32
                readonly property color ink: root.works || root.restart || root.updates.length ? Theme.accent : root.waiting ? Theme.warn : Theme.good
                color: Qt.rgba(ink.r, ink.g, ink.b, 0.16)
                Icon {
                    anchors.centerIn: parent
                    name: root.stage === "downloading" ? "ui:download" : root.works || root.updates.length && !root.restart ? "ui:update" : root.restart ? "ui:restart" : root.waiting === "paused" ? "ui:pause" : root.waiting ? "ui:clock" : "ui:check"
                    size: 32
                    color: disc.ink
                }
            }
            Column {
                anchors { left: disc.right; leftMargin: 22; right: go.left; rightMargin: 16; verticalCenter: disc.verticalCenter }
                spacing: 3
                Txt { width: parent.width; px: Theme.fontSize + 7; strong: true; text: root.headline() }
                Txt { width: parent.width; dim: true; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: root.subline() }
                Txt { visible: !!root.info.version; width: parent.width; dim: true; px: Theme.fontSize - 1; text: qsTr("Version %1").arg(root.info.version ?? "") + (root.config.Channel === "testing" ? "  ·  " + qsTr("Early updates") : "") }
            }
            Btn {
                id: go
                visible: root.known
                anchors { right: parent.right; rightMargin: 22; verticalCenter: disc.verticalCenter }
                kind: root.restart || root.updates.length && !root.works ? "primary" : "normal"
                busy: root.works || start.running
                enabled: !busy
                text: root.works ? qsTr("Working") : root.restart ? qsTr("Restart now") : root.updates.length ? qsTr("Get them now") : qsTr("Check now")
                onClicked: root.restart ? Session.restart() : start.run(["update"])
            }
            Progress { visible: root.works; anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 24 } part: root.stage === "looking" ? -1 : root.now.part ?? -1 }
        }
        Line {
            visible: root.problem !== "" && !root.works && root.leftOut.length === 0
            height: visible ? implicitHeight : 0
            icon: "ui:info"
            tint: Theme.warn
            title: qsTr("The last update could not be prepared")
            note: root.problem + " " + qsTr("MaxOS stayed as it was and tries again later.")
            Btn { text: qsTr("Try again now"); onClicked: start.run(["update-again"]) }
        }
        // What failed on this computer. The rest has arrived, and the next version of it is tried again.
        Line {
            readonly property string until: root.leftOut.map(x => x.until).sort().pop() ?? ""
            visible: root.leftOut.length > 0 && !root.works
            height: visible ? implicitHeight : 0
            icon: "ui:info"
            tint: Theme.warn
            title: qsTr("Left out: %1").arg(root.names(root.leftOut))
            note: (root.leftOut[0]?.why ?? "") + " " + (until ? qsTr("MaxOS tries again on %1.").arg(root.date(new Date(until) / 1000)) : qsTr("MaxOS takes the next version by itself."))
            Btn { text: qsTr("Try again now"); busy: start.running; enabled: !busy; onClicked: start.run(["update-again"]) }
        }
    }

    SetGroup {
        visible: root.updates.length > 0
        title: root.restart ? qsTr("Comes with the next restart") : qsTr("Available")
        Repeater {
            model: root.updates.slice(0, all.on ? 500 : 6)
            Line {
                id: item
                required property var modelData
                icon: modelData.security ? "ui:shield" : "ui:package"
                tint: modelData.security ? Theme.accent : Theme.textDim
                implicitHeight: note ? 58 : 48
                title: modelData.title
                note: modelData.fixes.length ? qsTr("Closes %n security hole(s)", "", modelData.fixes.length) : modelData.security ? qsTr("Security update") : ""
                Txt { anchors.verticalCenter: parent.verticalCenter; dim: true; text: item.modelData.steps }
            }
        }
        Line { id: all; property bool on: false; visible: root.updates.length > 6 && !on; height: visible ? implicitHeight : 0; icon: "ui:more"; title: qsTr("%n more", "", root.updates.length - 6); link: true; onClicked: on = true }
    }

    // ------------------------------------------------------------ What this version brought
    SetGroup {
        visible: (root.info.notes ?? []).length + (root.info.performance ?? []).length > 0
        title: qsTr("New in MaxOS %1").arg(root.info.version ?? "")
        Repeater {
            model: root.info.notes ?? []
            Line { required property string modelData; implicitHeight: 48; icon: "ui:sparkles"; title: modelData }
        }
        Repeater {
            model: root.info.performance ?? []
            Line {
                id: faster
                required property var modelData
                implicitHeight: 48
                icon: "ui:gauge"
                tint: Theme.good
                title: modelData.what
                Txt { anchors.verticalCenter: parent.verticalCenter; dim: true; text: faster.modelData.before + "  →" }
                Txt { anchors.verticalCenter: parent.verticalCenter; strong: true; color: Theme.good; text: faster.modelData.after }
            }
        }
    }

    // ------------------------------------------------------------ How they arrive
    SetGroup {
        title: qsTr("How updates arrive")
        SetChoice {
            icon: "ui:shield-check"; title: qsTr("Install by themselves"); room: 250
            value: root.config.Automatic ?? "all"
            options: [{ value: "all", text: qsTr("All updates") }, { value: "security", text: qsTr("Only security updates") }, { value: "off", text: qsTr("Nothing, only show them") }]
            onChosen: v => root.set("Automatic", v)
        }
        SetChoice {
            icon: "ui:restart"; title: qsTr("Restart"); note: qsTr("A restart puts a prepared update in place"); room: 250
            value: root.config.Restart ?? "free"
            options: [{ value: "free", text: qsTr("When nobody is signed in") }, { value: "night", text: qsTr("Also at night, when I'm away") }, { value: "never", text: qsTr("Only when I do it") }]
            onChosen: v => root.set("Restart", v)
        }
        Line {
            id: times
            readonly property string hours: root.config.Hours ?? ""
            readonly property int from: hours ? Number(hours.split("-")[0]) : 22
            readonly property int to: hours ? Number(hours.split("-")[1]) : 6
            readonly property var clock: Array.from({ length: 24 }, (_, h) => ({ value: h, text: root.hour(h) }))
            icon: "ui:clock"
            title: qsTr("Time")
            note: hours ? qsTr("Work in the background only then") : qsTr("In the background, and never during a game")
            Choice { visible: times.hours !== ""; width: 104; anchors.verticalCenter: parent.verticalCenter; options: times.clock; value: times.from; onChosen: v => root.set("Hours", v + "-" + times.to) }
            Txt { visible: times.hours !== ""; anchors.verticalCenter: parent.verticalCenter; dim: true; text: qsTr("to") }
            Choice { visible: times.hours !== ""; width: 104; anchors.verticalCenter: parent.verticalCenter; options: times.clock; value: times.to; onChosen: v => root.set("Hours", times.from + "-" + v) }
            Choice {
                width: times.hours ? 130 : 250
                anchors.verticalCenter: parent.verticalCenter
                value: times.hours ? "some" : "any"
                options: [{ value: "any", text: qsTr("Any time") }, { value: "some", text: qsTr("Only between") }]
                onChosen: v => root.set("Hours", v === "some" ? "22-6" : "")
            }
        }
        SetChoice {
            readonly property bool paused: Number(root.config.Paused ?? 0) > Date.now() / 1000
            icon: "ui:pause"; title: qsTr("Pause"); room: 250
            value: paused ? "until" : 0
            options: [{ value: 0, text: paused ? qsTr("Go on now") : qsTr("Not paused") }, ...(paused ? [{ value: "until", text: qsTr("Until %1").arg(root.date(root.config.Paused)) }] : []), { value: 7, text: qsTr("For a week") }, { value: 14, text: qsTr("For two weeks") }, { value: 35, text: qsTr("For five weeks") }]
            onChosen: v => { if (v !== "until") root.set("Paused", v) }
        }
        Line { visible: !more.on; height: visible ? implicitHeight : 0; icon: "ui:sliders"; title: qsTr("More choices"); note: qsTr("Drivers, firmware, apps, new versions, mobile data, early updates"); link: true; onClicked: more.on = true }
    }
    SetGroup {
        id: more
        property bool on: false
        visible: on
        SetSwitch { icon: "ui:gpu"; title: qsTr("Graphics and Wi-Fi drivers"); note: qsTr("From their makers, for hardware that needs them"); on: root.config.Drivers !== "no"; onToggled: v => root.set("Drivers", v ? "yes" : "no") }
        SetSwitch { icon: "ui:cpu"; title: qsTr("Firmware of devices"); note: qsTr("Only what can be installed safely, and only while the computer is plugged in"); on: root.config.Firmware !== "no"; onToggled: v => root.set("Firmware", v ? "yes" : "no") }
        SetSwitch { icon: "ui:apps"; title: qsTr("Apps"); note: qsTr("Flatpak, AppImage and Windows apps"); on: root.config.Apps !== "no"; onToggled: v => root.set("Apps", v ? "yes" : "no") }
        SetSwitch { icon: "ui:sparkles"; title: qsTr("New versions of MaxOS"); note: qsTr("The next big version, once it has proved itself. Your files, apps and settings stay."); on: root.config.Major !== "no"; onToggled: v => root.set("Major", v ? "yes" : "no") }
        SetSwitch { icon: "ui:mobile-data"; title: qsTr("Load over connections with a data limit"); on: root.config.Metered === "yes"; onToggled: v => root.set("Metered", v ? "yes" : "no") }
        SetSwitch { icon: "ui:clock"; title: qsTr("Early updates"); note: qsTr("Some days before everybody else, to help find mistakes. Not for a computer you depend on."); on: root.config.Channel === "testing"; onToggled: v => root.set("Channel", v ? "testing" : "stable") }
    }

    // ------------------------------------------------------------ What happened
    Item {
        width: parent.width
        height: 34
        Txt { x: 2; anchors.verticalCenter: parent.verticalCenter; text: qsTr("History"); strong: true; px: Theme.fontSize + 1 }
        Segments { anchors { right: parent.right; verticalCenter: parent.verticalCenter } value: root.security; options: [{ value: false, text: qsTr("Everything") }, { value: true, text: qsTr("Security") }]; onChosen: v => root.security = v }
    }
    SetGroup {
        id: past
        readonly property var entries: {
            const list = []
            for (const e of root.info.history ?? [])
                list.push(Object.assign({}, e, { packages: root.merged(e.packages), kind: e.kind ?? "system" }))
            for (const e of root.info.apps_history ?? []) { // the apps of one day are one entry
                const same = list.find(o => o.kind === "apps" && o.result === e.result && root.date(o.time) === root.date(e.time))
                if (same)
                    same.packages = same.packages.concat(root.merged(e.packages))
                else
                    list.push(Object.assign({}, e, { kind: "apps", packages: root.merged(e.packages) }))
            }
            if (root.security)
                for (const e of list)
                    e.packages = e.packages.filter(p => p.security)
            return list.filter(e => !root.security || e.result === "installed" && e.packages.length).sort((a, b) => b.time - a.time)
        }
        property int shown: 6
        Line { visible: past.entries.length === 0; height: visible ? implicitHeight : 0; icon: "ui:history"; title: root.security ? qsTr("No security update yet") : qsTr("No update yet"); note: qsTr("What MaxOS installs is listed here.") }
        Repeater {
            model: past.entries.slice(0, past.shown)
            Column {
                id: entry
                required property var modelData
                required property int index
                readonly property bool good: modelData.result === "installed"
                readonly property int fixes: modelData.packages.filter(p => p.security).length
                property bool open: false
                width: parent.width
                Line {
                    width: parent.width
                    last: true
                    icon: !entry.good ? "ui:undo" : entry.modelData.kind === "apps" ? "ui:apps" : entry.modelData.kind === "firmware" ? "ui:cpu" : entry.fixes ? "ui:shield-check" : "ui:check-circle"
                    tint: entry.good ? Theme.good : Theme.warn
                    title: entry.modelData.version ? qsTr("MaxOS %1").arg(entry.modelData.version) : entry.modelData.packages.length === 1 ? entry.modelData.packages[0].title : entry.modelData.kind === "apps" ? qsTr("%n app(s)", "", entry.modelData.packages.length) : qsTr("%n part(s) of the system", "", entry.modelData.packages.length)
                    note: [new Date(entry.modelData.time * 1000).toLocaleString(Qt.locale(), Locale.ShortFormat),
                           ({ undone: qsTr("Taken back by itself"), "taken back": qsTr("Taken back by you"), failed: qsTr("Left out") })[entry.modelData.result] ?? "",
                           entry.good && entry.fixes ? qsTr("%n security update(s)", "", entry.fixes) : ""].filter(x => x).join("  ·  ")
                    link: true
                    onClicked: entry.open = !entry.open
                }
                Column {
                    visible: entry.open
                    x: 56
                    width: parent.width - 76
                    spacing: 5
                    bottomPadding: 16
                    Txt { visible: !!entry.modelData.why; width: parent.width; text: entry.modelData.why ?? ""; wrapMode: Text.WordWrap; elide: Text.ElideNone; bottomPadding: 6 }
                    Repeater {
                        model: entry.open ? entry.modelData.notes ?? [] : []
                        Txt { required property string modelData; width: parent.width; text: "•  " + modelData; wrapMode: Text.WordWrap; elide: Text.ElideNone }
                    }
                    Repeater {
                        model: entry.open ? entry.modelData.packages : []
                        Column {
                            id: part
                            required property var modelData
                            width: parent.width
                            Item {
                                width: parent.width
                                height: name.height
                                Txt { id: name; width: parent.width * 0.55; text: part.modelData.title; px: Theme.fontSize - 1 }
                                Txt { anchors.right: parent.right; width: parent.width * 0.43; horizontalAlignment: Text.AlignRight; dim: true; px: Theme.fontSize - 1; text: part.modelData.steps }
                            }
                            Txt { visible: part.modelData.fixes.length > 0; width: parent.width; dim: true; px: Theme.fontSize - 2; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: qsTr("Closes %1").arg(part.modelData.fixes.slice(0, 12).join(", ") + (part.modelData.fixes.length > 12 ? " …" : "")) }
                        }
                    }
                }
                Rectangle { visible: entry.index < Math.min(past.entries.length, past.shown) - 1 || past.entries.length > past.shown; x: 18; width: parent.width - 36; height: 1; color: Theme.line; opacity: 0.6 }
            }
        }
        Line { visible: past.entries.length > past.shown; height: visible ? implicitHeight : 0; icon: "ui:more"; title: qsTr("Show more"); link: true; onClicked: past.shown += 20 }
    }
    SetGroup {
        Line {
            readonly property var last: (root.info.history ?? []).find(e => !e.kind)
            visible: last?.result === "installed" && !root.works
            height: visible ? implicitHeight : 0
            icon: "ui:undo"
            title: qsTr("Something is worse since the last update?")
            note: qsTr("Go back to the system before it. Your own files stay as they are.")
            Btn { text: qsTr("Take it back"); onClicked: back.open() }
        }
        SetLink { page: "restore"; icon: "ui:history"; title: qsTr("Restore points"); note: qsTr("Every earlier state of the system that MaxOS has kept") }
    }

    Job { id: first; auto: true; command: ["maxos-update", "status", "--json"]; onFinished: (code, output) => root.read(output) }
    Job { id: start; admin: true; onFinished: (code, output, error) => { if (code !== 0 && code !== 126) { bad.text = error || output; bad.open() } } }
    Job { id: change; admin: true; onFinished: (code, output, error) => { first.run(); if (code !== 0 && code !== 126) { bad.text = error || output; bad.open() } } }
    Job { id: undo; admin: true; onFinished: (code, output, error) => { if (code === 0) Session.restart(); else if (code !== 126) { bad.text = error || output; bad.open() } } }
    Ask { id: back; icon: "ui:undo"; title: qsTr("Take back the last update?"); text: qsTr("The computer restarts with the system from before the update. Apps and system settings that were added since then are gone as well. Your own files stay. MaxOS doesn't install the same update again by itself."); accept: qsTr("Take it back and restart"); danger: true; onAccepted: undo.run(["update-undo"]) }
    Ask { id: bad; icon: "ui:warning"; title: qsTr("This did not work"); cancel: "" }
}
