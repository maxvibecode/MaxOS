pragma Singleton
import QtQuick
import MaxOS

// What the person chose so far. "wish()" is the plan maxos-install carries out.
QtObject {
    id: root
    property int step: 0
    property bool loaded: false
    property string firmware
    property var disks: []
    property string diskPath
    readonly property var disk: disks.find(d => d.path === diskPath) ?? null
    property string mode: "erase" // or "alongside", "manual", "" for not chosen yet
    property real size: 0 // bytes for MaxOS beside another system
    property bool encrypt: false
    property string passphrase
    // Set up by hand: what happens to each partition
    property var deleted: []
    property string replace
    property var region: null
    property string home
    property bool homeFormat: false
    property string efi
    property string filesystem: "btrfs"

    property string language: Region.language.includes("_") ? Region.language : "en_US.UTF-8"
    property string keyboard: "us"
    property string timezone
    property string full
    property string user
    property string password
    property string computer: "maxos-pc"
    property bool autologin: false

    property var explained: null
    property string error
    property string log
    readonly property real gib: 1073741824

    function clearManual() { deleted = []; replace = ""; region = null; home = ""; homeFormat = false; efi = "" }
    function place(list) {
        disks = list
        const usable = list.filter(d => d.problem === "")
        if (!disk || disk.problem !== "") {
            // An empty drive first, then the largest that is built in
            const best = [...usable].sort((a, b) => (a.usb - b.usb) || (b.partitions.length === 0) - (a.partitions.length === 0) || b.size - a.size)[0]
            take(best ? best.path : "")
        }
        loaded = true
    }
    function take(path) {
        diskPath = path
        clearManual()
        const b = disk?.beside
        // Deleting something is never chosen beforehand
        mode = b && b.how ? "alongside" : disk?.partitions.length ? "" : "erase"
        size = b?.suggest ?? 0
    }
    function wish() {
        const w = { mode: mode, disk: diskPath, id: disk.id, filesystem: filesystem, computer: computer, language: language, timezone: timezone,
            keyboard: keyboard.split("(")[0], variant: keyboard.includes("(") ? keyboard.split("(")[1].replace(")", "") : "",
            user: { name: user, full: full, password: password, autologin: autologin } }
        if (encrypt)
            w.encrypt = passphrase
        if (mode === "alongside") {
            const b = disk.beside
            if (b.how === "shrink") {
                w.shrink = b.shrink
                w.size = size
            } else {
                w.region = [b.region[0] + b.region[1] - Math.min(size, b.region[1]), Math.min(size, b.region[1])]
            }
        } else if (mode === "manual") {
            w.delete = deleted
            if (replace !== "")
                w.replace = replace
            else if (region)
                w.region = region
            if (home !== "")
                w.home = { partition: home, format: homeFormat }
            if (efi !== "")
                w.efi = efi
        }
        return JSON.stringify(w)
    }
    readonly property bool driveReady: {
        if (!disk || disk.problem !== "" || mode === "")
            return false
        if (mode === "alongside" && !disk.beside?.how)
            return false
        return mode !== "manual" || replace !== "" || region !== null
    }
}
