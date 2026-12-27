import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Wallpaper")
    heading: Btn { kind: "primary"; icon: "ui:plus"; text: qsTr("Add a picture"); onClicked: pick.open() }
    property var pictures: (Look.revision, Look.wallpapers())
    function use(value) { Theme.set("wallpaper.file", value) }
    Item {
        width: parent.width
        height: Math.min(330, width * 0.42)
        Picture { id: big; anchors.horizontalCenter: parent.horizontalCenter; height: parent.height; width: height * 16 / 9; radius: Theme.radius; source: Theme.wallpaper }
        Rectangle { anchors { bottom: big.bottom; bottomMargin: 9; horizontalCenter: big.horizontalCenter } width: big.width * 0.86; height: 20; radius: Math.min(10, Theme.radius); color: Theme.glass; border { width: 1; color: Theme.line } }
    }
    Flow {
        id: grid
        readonly property int columns: Math.max(3, Math.floor(width / 190))
        readonly property real cell: (width - (columns - 1) * spacing) / columns
        width: parent.width
        spacing: 13
        Repeater {
            model: root.pictures
            Tap {
                id: tile
                required property var modelData
                readonly property bool on: Theme.wallpaper === modelData.value
                width: grid.cell
                height: width * 0.6
                label: modelData.name
                tip: modelData.name
                ringRadius: Theme.radius
                onClicked: root.use(modelData.value)
                Picture { anchors.fill: parent; radius: Theme.radiusM; source: tile.modelData.file }
                Rectangle { anchors { fill: parent; margins: -3 } visible: tile.on || tile.hovered; radius: Theme.radiusM + 3; color: "transparent"; border { width: 2; color: tile.on ? Theme.accent : Theme.textFaint } }
                Rectangle {
                    visible: tile.on
                    anchors { right: parent.right; top: parent.top; margins: 7 }
                    width: 22; height: 22; radius: 11
                    color: Theme.accent
                    Icon { anchors.centerIn: parent; name: "ui:check"; size: 14; color: Theme.onAccent }
                }
                Btn { visible: !tile.modelData.builtin && !tile.on && (tile.hovered || hovered); anchors { right: parent.right; bottom: parent.bottom; margins: 5 } implicitHeight: 28; icon: "ui:trash"; tip: qsTr("Remove"); onClicked: Look.removeWallpaper(tile.modelData.file) }
            }
        }
    }
    SetGroup {
        SetChoice {
            look: "wallpaper.mode"
            icon: "ui:fullscreen"
            title: qsTr("Fit")
            note: qsTr("How a picture with another shape fills the screen")
            options: [{ value: "fill", text: qsTr("Fill the screen") }, { value: "fit", text: qsTr("Show all of it") }, { value: "stretch", text: qsTr("Stretch") }, { value: "center", text: qsTr("Center") }, { value: "tile", text: qsTr("Tile") }]
        }
        SetChoice {
            id: every
            look: "wallpaper.every"
            def: 0
            icon: "ui:image"
            title: qsTr("Slideshow")
            note: qsTr("Change the picture by itself, using all pictures above")
            options: [{ value: 0, text: qsTr("Off") }, { value: 10, text: qsTr("Every 10 minutes") }, { value: 60, text: qsTr("Every hour") }, { value: 1440, text: qsTr("Every day") }]
        }
        Line {
            icon: "ui:palette"
            title: qsTr("Match the colors")
            note: qsTr("Use a color from this picture for buttons and highlights")
            Repeater {
                model: Look.colorsOf(Theme.wallpaper)
                Tap {
                    id: dot
                    required property string modelData
                    width: 30
                    height: 30
                    label: modelData
                    ringRadius: 15
                    onClicked: Theme.set("colors.accent", modelData)
                    Rectangle { anchors.centerIn: parent; width: dot.hovered ? 28 : 25; height: width; radius: width / 2; color: dot.modelData; border { width: Theme.accent == dot.modelData ? 3 : 1; color: Theme.accent == dot.modelData ? Theme.text : Theme.line } }
                }
            }
        }
    }
    SetGroup {
        title: qsTr("Desktop icons")
        SetSwitch { pref: "desktop.files"; def: true; icon: "ui:desktop"; title: qsTr("Show files on the desktop") }
        SetSwitch { pref: "desktop.computer"; def: true; icon: "ui:computer"; title: qsTr("Show “This computer”") }
        SetSwitch { pref: "desktop.trash"; def: true; icon: "ui:trash"; title: qsTr("Show the trash") }
        SetSegments { pref: "desktop.iconSize"; def: 48; icon: "ui:apps"; title: qsTr("Icon size"); options: [{ value: 40, text: qsTr("Small") }, { value: 48, text: qsTr("Medium") }, { value: 72, text: qsTr("Large") }] }
    }
    FilePicker { id: pick; title: qsTr("Choose a picture"); filters: [qsTr("Pictures") + "|*.jpg *.jpeg *.png *.webp *.bmp *.avif"]; onPicked: file => { const added = Look.addWallpaper(file); if (added !== "") root.use(added) } }
}
