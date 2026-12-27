import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Themes")
    note: qsTr("A theme holds everything about the look of MaxOS: colors, glass, wallpaper, taskbar, fonts, icons, sounds and shortcuts.")
    heading: [
        Btn { icon: "ui:folder-open"; text: qsTr("Open a theme file"); onClicked: pick.open() },
        Btn { kind: "primary"; icon: "ui:save"; text: qsTr("Save my theme"); onClicked: { name.text = ""; save.open(); name.take() } }
    ]
    property var themes: (Theme.radius, Look.revision, Theme.available())
    // A file from somebody else is asked about first
    function offer(file) {
        const inside = Theme.inside(file)
        if (inside.name === undefined) {
            bad.open()
            return
        }
        take.file = file
        take.name = inside.name
        take.commands = inside.commands
        also.on = false
        take.open()
    }
    function look() {
        if (Setup.page === "themes" && Setup.part.startsWith("/")) { // opened in Files
            const file = Setup.part
            Setup.part = ""
            offer(file)
        }
    }
    Connections { target: Setup; function onShown(page) { root.look() } }
    Component.onCompleted: look()
    Flow {
        id: grid
        readonly property int columns: Math.max(2, Math.floor(width / 250))
        readonly property real cell: (width - (columns - 1) * spacing) / columns
        width: parent.width
        spacing: 16
        Repeater {
            model: root.themes
            Tap {
                id: tile
                required property var modelData
                width: grid.cell
                height: width * 0.6 + 38
                label: modelData.name
                buttons: Qt.LeftButton | Qt.RightButton
                onClicked: Theme.apply(modelData.path)
                Picture {
                    id: picture
                    width: parent.width
                    height: parent.width * 0.6
                    radius: Theme.radius
                    source: tile.modelData.wallpaper
                }
                Rectangle {
                    id: glass
                    readonly property bool dark: tile.modelData.dark
                    readonly property color base: tile.modelData.base !== "" ? tile.modelData.base : dark ? "#12141c" : "#f3f5fb"
                    x: 14
                    y: 14
                    width: parent.width * 0.46
                    height: picture.height * 0.56
                    radius: tile.modelData.corners * 0.6
                    color: Theme.alpha(base, 0.74)
                    border { width: 1; color: dark ? "#30ffffff" : "#28000000" }
                    Column {
                        x: 10
                        y: 11
                        spacing: 7
                        Rectangle { width: glass.width * 0.5; height: 6; radius: 3; color: glass.dark ? "#ddffffff" : "#cc101420" }
                        Rectangle { width: glass.width * 0.7; height: 4; radius: 2; color: glass.dark ? "#66ffffff" : "#66101420" }
                        Rectangle { width: glass.width * 0.6; height: 4; radius: 2; color: glass.dark ? "#66ffffff" : "#66101420" }
                    }
                    Rectangle { anchors { left: parent.left; bottom: parent.bottom; margins: 10 } width: 34; height: 11; radius: Math.min(5.5, glass.radius); color: tile.modelData.accent }
                }
                Rectangle {
                    anchors { bottom: picture.bottom; bottomMargin: 8; horizontalCenter: picture.horizontalCenter }
                    width: picture.width * 0.62
                    height: 15
                    radius: Math.min(7, tile.modelData.corners * 0.6)
                    color: Theme.alpha(glass.base, 0.76)
                    border { width: 1; color: glass.border.color }
                    Row {
                        anchors.centerIn: parent
                        spacing: 6
                        Repeater { model: [tile.modelData.accent, tile.modelData.accent2, glass.dark ? "#ccffffff" : "#aa101420", tile.modelData.accent]; Rectangle { required property var modelData; width: 7; height: 7; radius: 2; color: modelData } }
                    }
                }
                Rectangle {
                    anchors { fill: picture; margins: -3 }
                    visible: tile.modelData.current || tile.hovered
                    radius: Theme.radius + 3
                    color: "transparent"
                    border { width: 2; color: tile.modelData.current ? Theme.accent : Theme.textFaint }
                }
                Icon { id: tick; visible: tile.modelData.current; anchors { left: parent.left; leftMargin: 3; bottom: parent.bottom; bottomMargin: 7 } name: "ui:check-circle"; size: 17; color: Theme.accent }
                Txt { anchors { left: parent.left; leftMargin: tick.visible ? 27 : 3; right: bin.left; bottom: parent.bottom; bottomMargin: 6 } text: tile.modelData.name; font.weight: Font.Medium }
                Btn {
                    id: bin
                    visible: !tile.modelData.builtin && tile.hovered || bin.hovered
                    anchors { right: parent.right; bottom: parent.bottom }
                    kind: "subtle"
                    implicitHeight: 30
                    icon: "ui:trash"
                    tip: qsTr("Delete this theme")
                    onClicked: { drop.path = tile.modelData.path; drop.name = tile.modelData.name; drop.open() }
                }
            }
        }
    }
    SetGroup {
        title: qsTr("Change parts of it")
        SetSegments { look: "mode"; icon: Theme.dark ? "ui:moon" : "ui:sun"; title: qsTr("Mode"); options: [{ value: "dark", text: qsTr("Dark"), icon: "ui:moon" }, { value: "light", text: qsTr("Light"), icon: "ui:sun" }] }
        SetLink { page: "wallpaper"; icon: "ui:wallpaper"; title: qsTr("Wallpaper"); note: qsTr("Pictures, your own photos and a slideshow") }
        SetLink { page: "colors"; icon: "ui:palette"; title: qsTr("Colors and glass"); note: qsTr("Accent color, blur, transparency, corners and shadows") }
        SetLink { page: "taskbar"; icon: "ui:taskbar"; title: qsTr("Taskbar"); note: qsTr("Position, size and what it shows") }
        SetLink { page: "start"; icon: "ui:apps"; title: qsTr("Start menu"); note: qsTr("Layout and pinned apps") }
        SetLink { page: "fonts"; icon: "ui:font"; title: qsTr("Fonts and icons"); note: qsTr("Text size, icon and pointer themes") }
        SetLink { page: "animations"; icon: "ui:sparkles"; title: qsTr("Animations and sounds") }
        SetLink { page: "shortcuts"; icon: "ui:keyboard"; title: qsTr("Shortcuts") }
    }
    SetGroup {
        title: qsTr("Share")
        Line {
            icon: "ui:share"
            title: qsTr("Share your setup as one file")
            note: qsTr("The file has your whole look inside, with your wallpaper. Open it on another computer to get the same setup.")
            Btn { text: qsTr("Save a file…"); onClicked: share.save((Theme.value("name") || "MaxOS") + ".maxtheme") }
        }
        Line {
            icon: "ui:undo"
            title: qsTr("Start over")
            note: qsTr("Go back to the look MaxOS came with. Themes you saved stay.")
            Btn { text: qsTr("Reset"); onClicked: reset.open() }
        }
    }
    FilePicker { id: pick; title: qsTr("Open a theme"); filters: [qsTr("MaxOS themes") + "|*.maxtheme"]; onPicked: file => root.offer(file); onFailed: message => { bad.text = message; bad.open() } }
    FilePicker { id: share; title: qsTr("Save the theme file"); filters: [qsTr("MaxOS themes") + "|*.maxtheme"]; onPicked: file => Theme.save(file.endsWith(".maxtheme") ? file : file + ".maxtheme", Theme.value("name") || "MaxOS") }
    Ask {
        id: take
        property string file
        property string name
        property var commands: []
        icon: "ui:palette"
        title: qsTr("Use the theme “%1”?").arg(take.name)
        text: qsTr("Colors, wallpaper, taskbar and sounds change to it. Save your own look first if you want to keep it.")
        accept: qsTr("Use it")
        onAccepted: {
            const path = Look.importTheme(take.file)
            if (path === "" || !Theme.apply(path, also.on))
                bad.open()
        }
        Column {
            width: parent.width
            spacing: 10
            visible: take.commands.length > 0
            Row {
                width: parent.width
                spacing: 12
                Txt { width: parent.width - also.width - 12; anchors.verticalCenter: parent.verticalCenter; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: qsTr("Also take its shortcuts that start programs. Only do this if you know who made the file."); TapHandler { onTapped: also.toggled(!also.on) } }
                Toggle { id: also; label: qsTr("Also take its shortcuts that start programs"); anchors.verticalCenter: parent.verticalCenter; onToggled: v => on = v }
            }
            Repeater {
                model: take.commands.slice(0, 5)
                Txt { required property var modelData; width: parent?.width ?? 0; dim: true; font.family: Theme.monoFont; px: Theme.fontSize - 1; text: Shortcuts.shown(modelData.keys ?? "") + "   " + (modelData.command ?? "") }
            }
        }
    }
    Ask { id: bad; title: qsTr("This file could not be used"); text: qsTr("It is not a MaxOS theme, or it is damaged."); cancel: "" }
    Ask {
        id: save
        icon: "ui:save"
        title: qsTr("Save my theme")
        text: qsTr("Your current look, with everything you changed, gets its own place among the themes.")
        accept: qsTr("Save")
        ready: Look.safeName(name.text) !== ""
        onAccepted: {
            const path = Look.themeFolder() + "/" + Look.safeName(name.text) + ".maxtheme"
            Theme.save(path, Look.safeName(name.text))
            Theme.apply(path)
        }
        Field { id: name; width: parent.width; hint: qsTr("Name") }
    }
    Ask { id: drop; property string path; property string name; icon: "ui:trash"; danger: true; title: qsTr("Delete “%1”?").arg(drop.name); text: qsTr("The theme file is removed from this computer. Your current look stays as it is."); accept: qsTr("Delete"); onAccepted: Look.removeTheme(path) }
    Ask { id: reset; icon: "ui:undo"; title: qsTr("Go back to the original look?"); text: qsTr("Colors, wallpaper, taskbar and everything else on these pages change back. Save your theme first if you want to keep it."); accept: qsTr("Reset"); onAccepted: { for (const t of root.themes) if (t.builtin && t.name === "MaxOS Dark") Theme.apply(t.path) } }
}
