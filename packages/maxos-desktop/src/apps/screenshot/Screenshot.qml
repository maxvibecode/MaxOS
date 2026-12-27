import QtQuick
import MaxOS

// Takes a picture of an area, a window or a whole display
Item {
    id: root
    property string mode: "area"
    property bool showing: false
    property bool film: false // record a video instead
    property bool sound: false
    function opened(args) { start(args[0] ?? "area", Number(args[1] ?? 0)) }
    function start(what, seconds) {
        mode = what === "open" ? "area" : what
        film = what === "record"
        if (film)
            mode = "area"
        showing = false
        wait.interval = Math.max(20, (seconds || 0) * 1000)
        wait.restart()
    }
    function finish(file) {
        showing = false
        if (file)
            Apps.run(["maxos-shell", "do", "shot:" + file])
        Qt.quit()
    }
    function record(display, x, y, w, h) {
        showing = false
        // Even sizes: video needs them
        const place = Math.round(display.virtualX + x) + "," + Math.round(display.virtualY + y) + " " + Math.floor(w / 2) * 2 + "x" + Math.floor(h / 2) * 2
        Apps.run(["maxos-shell", "do", "record:" + (sound ? "sound" : "quiet") + ":" + place])
        Qt.quit()
    }
    Component.onCompleted: start(startArguments[0] ?? "area", Number(startArguments[1] ?? 0))
    Timer { id: wait; onTriggered: root.mode === "window" && !root.film ? Shooter.grabWindow() : Shooter.grab() }
    Connections {
        target: Shooter
        function onTaken() {
            if (root.mode === "screen" && !root.showing && !root.film)
                root.finish(Shooter.save((Windows.active?.displays[0]) ?? Screens.first.name))
            else
                root.showing = true
        }
        function onWindowTaken(file) { root.finish(file) }
    }
    Instantiator {
        model: root.showing ? Screens.list : []
        ShotOverlay { required property var modelData; display: modelData; shooter: root }
    }
}
