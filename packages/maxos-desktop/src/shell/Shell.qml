import QtQuick
import MaxOS

Item {
    id: root
    // Called when the shell is started a second time with a request
    function opened(args) {
        const what = args[0] ?? ""
        if (what === "do")
            act(args[1] ?? "")
        else if (what !== "")
            Ctl.toggle(what, null, args[1])
    }
    // What is on the screen, for the automated tests
    function status() {
        return JSON.stringify({ open: Ctl.open, notes: Notifications.titles(), question: Consent.active ? Consent.question.title : "", windows: Windows.list.map(w => ({ title: w.title, app: w.app, id: w.windowId, active: w.active })) })
    }
    function act(name) {
        const [what, detail] = name.split(":")
        const rest = name.slice(what.length + 1)
        switch (what) {
        case "shot":
            Ctl.play("screen-capture")
            Clipboard.putPicture(rest)
            Notifications.tell(qsTr("Screenshot saved"), qsTr("It is in your pictures and in the clipboard."), "org.maxos.Screenshot",
                [{ key: "openfile:" + rest, label: qsTr("Open") }, { key: "showfile:" + rest, label: qsTr("Show in Files") }], rest)
            break
        case "sharing": Consent.sharing = detail === "on"; break // from the portal
        case "record": Recorder.start(name.slice(name.indexOf(":", 7) + 1), detail === "sound"); break
        case "openfile": Apps.open(rest); break
        case "showfile": Apps.run(["maxos-files", "--select", rest]); break
        case "dark": Session.screensOff(); break
        case "start": Ctl.toggle("start"); break
        case "search": Ctl.show("start"); break
        case "quick": Ctl.toggle("quick"); break
        case "center": Ctl.toggle("center"); break
        case "tasks": Ctl.toggle("tasks"); break
        case "run": Ctl.toggle("run"); break
        case "clipboard": Ctl.toggle("clipboard"); break
        case "emoji": Ctl.toggle("emoji"); break
        case "power": Ctl.toggle("power"); break
        case "project": Ctl.toggle("quick", null, "displays"); break
        case "keys": Ctl.toggle("keys"); break
        case "desktop": Windows.toggleDesktop(); break
        case "swipe": // three or four fingers on the touchpad
            if (detail === "down") { if (Ctl.open === "tasks") Ctl.close(); else Windows.showDesktop(true) }
            else if (!Windows.showDesktop(false)) Ctl.show("tasks")
            break
        case "newdesktop": Desks.add(); fresh.start(); break
        case "closedesktop": Desks.remove(Workspaces.current); break
        case "tools": bars.first?.showTools(); break
        case "snap": snapMenu.openFor(Windows.active); break
        case "web": Apps.open("https://"); break
        case "command": Apps.runLine(name.slice(8)); break
        case "lock": Session.lock(); break
        case "screenshot": Ctl.close(); Apps.run(["maxos-screenshot", detail ?? "area"]); break
        case "settings": Ctl.settings(detail); break
        case "open": Apps.launch(name.slice(5)); break
        case "task": bars.first?.activate(Number(detail)); break
        case "volume": volume(detail); break
        case "brightness":
            Power.brightness = Power.brightness + (detail === "up" ? 5 : -5)
            osd.show("brightness")
            break
        case "media":
            if (detail === "next") Media.next()
            else if (detail === "previous") Media.previous()
            else if (detail === "stop") Media.stop()
            else Media.toggle()
            break
        case "powerkey": press(Prefs.get("power.button", "menu")); break
        case "sleep": Session.suspend(); break
        case "restart": Session.restart(); break
        case "forget": Clipboard.clear(); Recents.clear(); break
        case "layout":
            ShellLink.setKeyboardLayout((ShellLink.keyboardLayoutIndex + 1) % Math.max(1, ShellLink.keyboardLayouts))
            osd.show("layout")
            break
        }
    }
    function press(what) {
        if (what === "menu") Ctl.toggle("power")
        else if (what === "off") Session.shutDown()
        else if (what === "sleep") Session.suspend()
        else if (what === "lock") { Session.lock(); Session.screensOff() }
    }
    function volume(what) {
        if (what === "up") Audio.volume = Math.min(100, Audio.volume + 5)
        else if (what === "down") Audio.volume = Math.max(0, Audio.volume - 5)
        else if (what === "mute") Audio.muted = !Audio.muted
        else if (what === "mic") Audio.micMuted = !Audio.micMuted
        osd.show(what === "mic" ? "mic" : "volume")
        if (what !== "mic")
            Ctl.play("audio-volume-change")
    }

    Connections {
        target: ShellLink
        function onAction(name) { root.act(name) }
        function onOutsidePressed() { Ctl.close() }
    }
    Connections {
        target: Apps
        function onLaunched() { Ctl.close() }
    }
    Connections {
        target: Notifications
        function onOwnAction(action) { root.act(action) }
    }
    // What the update service has to say. It works in the background, so this is rare.
    Connections {
        target: Updates
        function onChanged() { root.tellNews() }
    }
    Timer { interval: 6000; running: true; onTriggered: root.tellNews() } // after signing in: first the desktop
    function tellNews() {
        const news = Updates.unseen()
        const look = { key: "settings:update", label: qsTr("What is new") }
        if (news.kind === "installed")
            Notifications.tell(qsTr("MaxOS was updated"), qsTr("Everything is up to date."), "ui:check-circle", [look])
        else if (news.kind === "undone")
            Notifications.tell(qsTr("An update was taken back"), qsTr("MaxOS did not start well with it, so the version before is back. Nothing is lost."), "ui:undo", [{ key: "settings:update", label: qsTr("Details") }])
        else if (news.kind === "waiting")
            Notifications.tell(qsTr("An update is waiting for a restart"), qsTr("It is ready. The restart takes a few seconds longer than usual."), "ui:update", [{ key: "restart", label: qsTr("Restart now") }, look])
        else if (news.kind === "firmware")
            Notifications.tell(qsTr("A device got new firmware"), qsTr("It is used from the next restart on."), "ui:cpu", [{ key: "settings:update", label: qsTr("Details") }])
    }
    Connections {
        target: Session
        function onLid(closed) { Displays.setLid(closed) }
    }
    Connections {
        target: Displays
        function onShut() { root.press(Prefs.get(Power.onBattery ? "power.battery.lid" : "power.plugged.lid", "sleep")) }
    }
    // The saving mode below 20 percent, and back when the charger is in
    property string modeBefore
    property int batteryNote: 0 // the notice about it, which changes instead of piling up
    Connections {
        target: Power
        function onChanged() {
            const save = Power.onBattery && Power.level <= 20 && Prefs.get("power.battery.saver", true)
            if (save && root.modeBefore === "" && Power.modes.includes("power-saver") && Power.mode !== "power-saver") {
                root.modeBefore = Power.mode
                Power.mode = "power-saver"
            } else if (!save && root.modeBefore !== "") {
                Power.mode = root.modeBefore
                root.modeBefore = ""
            }
            if (root.batteryNote && (Power.charging || Power.full)) {
                Notifications.dismiss(root.batteryNote)
                root.batteryNote = 0
            }
        }
        function onLow(level) {
            const last = level <= 5
            root.batteryNote = Notifications.tell(qsTr("Battery is at %1 percent").arg(level),
                last ? qsTr("Save your work and plug in your computer. At 2 percent it turns itself off.") : qsTr("Plug in your computer soon."), "battery-low", [], "", root.batteryNote, last)
            Ctl.play("battery-low")
        }
    }

    // Slideshow: another wallpaper every few minutes
    Timer {
        readonly property int every: (Theme.wallpaper, Theme.value("wallpaper.every") ?? 0)
        interval: 60000
        repeat: true
        running: every > 0
        onTriggered: {
            const now = Date.now() / 60000
            const last = Prefs.get("wallpaper.changed", 0)
            if (now - last < every)
                return
            const others = Look.wallpapers().filter(w => w.value !== Theme.wallpaper)
            Prefs.set("wallpaper.changed", now)
            if (last > 0 && others.length > 0)
                Theme.set("wallpaper.file", others[Math.floor(Math.random() * others.length)].value)
        }
    }
    TouchKeys { wanted: Ctl.typing || (Prefs.revision, Prefs.get("accessibility.keyboard", false)) }
    Connections {
        target: ShellLink
        function onTextWanted(wanted) {
            if (wanted) {
                left.stop()
                Ctl.typing = true
            } else {
                left.restart() // the next field may follow at once
            }
        }
    }
    Timer { id: left; interval: 350; onTriggered: Ctl.typing = false }

    Instantiator {
        model: Screens.list
        Desktop { required property var modelData; display: modelData; icons: desktop }
        onObjectAdded: (index, object) => { if (index === 0) desktop.paper = object }
    }
    DesktopIcons { id: desktop }
    Instantiator {
        id: bars
        property var first: null
        model: Screens.list
        Taskbar { required property var modelData; display: modelData }
        onObjectAdded: (index, object) => { if (index === 0) first = object }
    }
    Late { name: "start"; rest: 0; StartMenu {} }
    Late { name: "quick"; QuickSettings {} }
    Late { name: "center"; Center {} }
    MenuPanel {}
    TipPanel {}
    Late { wanted: Peek.owner !== null; PeekPanel {} }
    Late { name: "tasks"; TaskView {} }
    SnapMenu { id: snapMenu; onWantedChanged: if (wanted && assist.made) assist.made.wanted = false }
    // A new desktop appears after the window manager has read the new list
    Timer { id: fresh; interval: 260; onTriggered: Workspaces.activate(Workspaces.names.length - 1) }
    // After snapping a window: offer another one for the free half
    Late { id: assist; SnapAssist {} }
    Connections {
        target: ShellLink
        function onSnapped(output, free) {
            if (free.width > 0 && Prefs.get("windows.snapAssist", true))
                assist.need().offer(output, free)
            else if (assist.made)
                assist.made.wanted = false
        }
    }
    Late { name: "clipboard"; ClipboardPanel {} }
    Late { name: "emoji"; EmojiPanel {} }
    Late { name: "run"; RunBox {} }
    Late { name: "power"; PowerPanel {} }
    Late { name: "keys"; KeysPanel {} }
    Late { wanted: AuthAgent.active; AuthPanel {} }
    Late { wanted: Consent.active; AskPanel {} }
    Toasts {}
    Osd { id: osd }
}
