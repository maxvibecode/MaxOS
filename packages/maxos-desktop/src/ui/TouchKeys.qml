import QtQuick
import MaxOS

// The keyboard on the screen. It is a program of its own, only there while someone wants it.
Job {
    property bool wanted: false
    function hex(c) { return String(c).slice(-6) }
    // It draws keys instead of what is below them, not on top of it. So their colors are mixed here.
    function key(strength) { return hex(Qt.tint(Theme.solid, Theme.alpha(Theme.text, strength))) + "f7" }
    command: ["wvkbd-mobintl", "-L", "300", "--landscape-layers", "full,landscapespecial,emoji", "-R", String(Theme.radiusM), "--fn", Theme.font + " " + (Theme.fontSize + 3), "--bg", hex(Theme.solid) + "f2", "--fg", key(0.11), "--fg-sp", key(0.19),
        "--press", hex(Theme.accent), "--press-sp", hex(Theme.accent), "--text", hex(Theme.text), "--text-sp", hex(Theme.text)]
    onWantedChanged: wanted ? run() : stop()
    Component.onCompleted: if (wanted) run()
}
