import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Display")
    property int chosen: 0
    readonly property var all: Displays.list
    readonly property var one: all[Math.min(chosen, all.length - 1)] ?? null
    property var before: null

    function change(what, ask) {
        const list = root.all.map((d, i) => i === root.all.indexOf(root.one) ? Object.assign({}, d, what) : Object.assign({}, d))
        if (!ask) {
            Displays.apply(list)
            return
        }
        before = root.all.map(d => Object.assign({}, d))
        Displays.apply(list, false)
        keep.rest = 15
        keep.open()
    }
    readonly property var sizes: {
        const seen = {}, out = []
        for (const m of one?.modes ?? []) {
            const key = m.width + "x" + m.height
            if (!seen[key]) {
                seen[key] = true
                out.push({ value: key, text: m.width + " × " + m.height + (m.preferred ? "  " + qsTr("(best)") : ""), area: m.width * m.height })
            }
        }
        return out.sort((a, b) => b.area - a.area)
    }
    readonly property var rates: (one?.modes ?? []).filter(m => m.width === one.width && m.height === one.height).map(m => m.refresh).sort((a, b) => b - a)
        .filter((r, i, l) => i === 0 || Math.abs(l[i - 1] - r) > 0.2).map(r => ({ value: r, text: qsTr("%1 Hz").arg(Math.round(r * 100) / 100) }))
    readonly property real fitting: one ? Displays.fittingScale(one.width, one.height, one.millimeters) : 1

    // Where the displays stand
    SetGroup {
        visible: root.all.length > 1
        title: qsTr("Arrange your displays")
        note: qsTr("Drag them to where they stand on your desk.")
        Item {
            id: table
            width: parent.width
            height: 250
            readonly property var logical: root.all.map(d => { const turned = d.turn % 2 === 1; return { x: d.x, y: d.y, w: (turned ? d.height : d.width) / d.scale, h: (turned ? d.width : d.height) / d.scale } })
            readonly property real x0: Math.min(...logical.map(r => r.x))
            readonly property real y0: Math.min(...logical.map(r => r.y))
            readonly property real x1: Math.max(...logical.map(r => r.x + r.w))
            readonly property real y1: Math.max(...logical.map(r => r.y + r.h))
            readonly property real zoom: Math.min((width - 120) / (x1 - x0), (height - 60) / (y1 - y0))
            Repeater {
                model: root.all
                Rectangle {
                    id: box
                    required property var modelData
                    required property int index
                    readonly property var rect: table.logical[index] ?? { x: 0, y: 0, w: 1, h: 1 }
                    visible: modelData.enabled
                    x: (table.width - (table.x1 - table.x0) * table.zoom) / 2 + (rect.x - table.x0) * table.zoom
                    y: (table.height - (table.y1 - table.y0) * table.zoom) / 2 + (rect.y - table.y0) * table.zoom
                    width: rect.w * table.zoom - 4
                    height: rect.h * table.zoom - 4
                    radius: Theme.radiusM
                    color: index === root.chosen ? Theme.alpha(Theme.accent, 0.35) : Theme.cardHover
                    border { width: index === root.chosen ? 2 : 1; color: index === root.chosen ? Theme.accent : Theme.line }
                    Column {
                        anchors.centerIn: parent
                        width: parent.width - 12
                        Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: String(box.index + 1); px: 24; strong: true }
                        Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: box.modelData.title; dim: true; px: Theme.fontSize - 2 }
                    }
                    MouseArea {
                        anchors.fill: parent
                        drag.target: box
                        onPressed: root.chosen = box.index
                        onReleased: {
                            if (!drag.active)
                                return
                            // Snap to the nearest edge of another display, so no gap is left between them
                            let x = (box.x - (table.width - (table.x1 - table.x0) * table.zoom) / 2) / table.zoom + table.x0
                            let y = (box.y - (table.height - (table.y1 - table.y0) * table.zoom) / 2) / table.zoom + table.y0
                            const w = box.rect.w, h = box.rect.h
                            let best = null
                            table.logical.forEach((r, i) => {
                                if (i === box.index || !root.all[i].enabled)
                                    return
                                const along = (v, a, b, len) => Math.abs(v - a) < 60 ? a : Math.abs(v + len - b) < 60 ? b - len : v
                                const cy = Math.max(r.y - h + 80, Math.min(r.y + r.h - 80, along(y, r.y, r.y + r.h, h)))
                                const cx = Math.max(r.x - w + 80, Math.min(r.x + r.w - 80, along(x, r.x, r.x + r.w, w)))
                                for (const p of [[r.x - w, cy], [r.x + r.w, cy], [cx, r.y - h], [cx, r.y + r.h]]) {
                                    const far = Math.hypot(p[0] - x, p[1] - y)
                                    if (!best || far < best.far)
                                        best = { far, x: p[0], y: p[1] }
                                }
                            })
                            if (best)
                                root.change({ x: Math.round(best.x), y: Math.round(best.y) }, false)
                        }
                    }
                }
            }
        }
        SetChoice {
            icon: "ui:monitors"
            title: qsTr("With several displays")
            value: ""
            room: 260
            options: [{ value: "", text: qsTr("Choose…") }, { value: "extend", text: qsTr("Extend the desktop") }, { value: "mirror", text: qsTr("Same picture on all") }, { value: "internal", text: qsTr("Only the first display") }, { value: "external", text: qsTr("Only the second display") }]
            onChosen: v => { if (v !== "") Displays.project(v) }
        }
    }
    SetGroup {
        visible: root.one !== null
        title: root.one ? root.one.title : ""
        SetSwitch { visible: root.all.length > 1; height: visible ? implicitHeight : 0; icon: "ui:monitor"; title: qsTr("Use this display"); on: root.one?.enabled ?? true; usable: !on || root.all.filter(d => d.enabled).length > 1; onToggled: v => root.change({ enabled: v }, v) }
        SetSwitch { visible: root.all.length > 1; height: visible ? implicitHeight : 0; icon: "ui:star"; title: qsTr("Main display"); note: qsTr("The desktop icons and new messages appear on it"); on: Screens.first?.name === root.one?.name; usable: !on && (root.one?.enabled ?? false); onToggled: v => { if (v) Prefs.set("display.main", root.one.name) } }
        Line {
            visible: Power.hasBrightness && (root.one?.internal ?? false)
            height: visible ? implicitHeight : 0
            icon: "ui:sun"
            title: qsTr("Brightness")
            Bar { width: 250; anchors.verticalCenter: parent.verticalCenter; label: qsTr("Brightness"); from: 1; value: Power.brightness; onMoved: v => Power.brightness = v; showValue: true }
        }
        SetChoice {
            icon: "ui:zoom-in"
            title: qsTr("Size of text and windows")
            note: qsTr("Larger is easier to read, smaller fits more")
            value: root.one?.scale ?? 1
            options: [1, 1.25, 1.5, 1.75, 2, 2.25, 2.5, 3].concat([1, 1.25, 1.5, 1.75, 2, 2.25, 2.5, 3].includes(root.one?.scale ?? 1) ? [] : [root.one.scale]).sort((a, b) => a - b)
                .map(s => ({ value: s, text: qsTr("%1 %").arg(Math.round(s * 100)) + (Math.abs(s - root.fitting) < 0.01 ? "  " + qsTr("(best)") : "") }))
            onChosen: v => root.change({ scale: v }, false)
        }
        SetChoice {
            icon: "ui:fullscreen"
            title: qsTr("Resolution")
            value: root.one ? root.one.width + "x" + root.one.height : ""
            options: root.sizes
            onChosen: v => {
                const [w, h] = v.split("x").map(Number)
                const best = root.one.modes.filter(m => m.width === w && m.height === h).sort((a, b) => b.refresh - a.refresh)[0]
                root.change({ width: w, height: h, refresh: best.refresh }, true)
            }
        }
        SetChoice { visible: (root.one?.refresh ?? 0) > 0; height: visible ? implicitHeight : 0; icon: "ui:refresh"; title: qsTr("Refresh rate"); note: qsTr("Higher makes motion smoother"); value: (root.rates.find(r => Math.abs(r.value - (root.one?.refresh ?? 0)) < 0.2) ?? root.rates[0])?.value; options: root.rates; onChosen: v => root.change({ refresh: v }, true) }
        SetChoice {
            icon: "ui:undo"
            title: qsTr("Rotation")
            value: root.one?.turn ?? 0
            options: [{ value: 0, text: qsTr("Landscape") }, { value: 1, text: qsTr("Portrait, turned left") }, { value: 2, text: qsTr("Upside down") }, { value: 3, text: qsTr("Portrait, turned right") }]
            onChosen: v => root.change({ turn: v }, true)
        }
    }
    SetGroup {
        title: qsTr("Night light")
        note: qsTr("Warmer colors in the evening are easier on the eyes.")
        SetSwitch { icon: "ui:night-light"; title: qsTr("Night light"); note: NightLight.available ? "" : qsTr("This display cannot change its colors"); usable: NightLight.available; on: (Prefs.revision, NightLight.on); onToggled: v => Prefs.set("nightlight.on", v) }
        SetBar { pref: "nightlight.warmth"; def: 55; from: 10; to: 100; icon: "ui:sun-low"; title: qsTr("Warmth"); low: qsTr("Light"); high: qsTr("Strong") }
        SetSwitch { id: timed; pref: "nightlight.schedule"; icon: "ui:clock"; title: qsTr("Turn on by itself") }
        Line {
            visible: timed.on
            height: visible ? implicitHeight : 0
            icon: "ui:moon"
            title: qsTr("From and until")
            Choice { width: 100; options: root.hours; value: Setup.read("", "nightlight.from", "20:00"); onChosen: v => Prefs.set("nightlight.from", v) }
            Txt { text: "–"; anchors.verticalCenter: parent.verticalCenter }
            Choice { width: 100; options: root.hours; value: Setup.read("", "nightlight.to", "07:00"); onChosen: v => Prefs.set("nightlight.to", v) }
        }
    }
    readonly property var hours: Array.from({ length: 48 }, (_, i) => String(Math.floor(i / 2)).padStart(2, "0") + (i % 2 ? ":30" : ":00"))
    SetGroup {
        title: qsTr("Games and video")
        SetSwitch { pref: "display.adaptiveSync"; def: true; icon: "ui:gamepad"; title: qsTr("Variable refresh rate"); note: qsTr("For full-screen games, on displays with FreeSync or G-Sync") }
        SetSwitch { pref: "display.tearing"; icon: "ui:bolt"; title: qsTr("Fastest reaction in games"); note: qsTr("Lets full-screen games show pictures at once. Fast motion can look torn.") }
    }
    Ask {
        id: keep
        property int rest: 15
        title: qsTr("Keep these settings?")
        text: qsTr("If you do not answer, the old settings come back in %n second(s).", "", rest)
        accept: qsTr("Keep")
        cancel: qsTr("Go back")
        onAccepted: Displays.apply(Displays.list)
        onRejected: Displays.apply(root.before)
        Timer { running: keep.shown; repeat: true; interval: 1000; onTriggered: if (--keep.rest <= 0) keep.refuse() }
    }
}
