import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Games")
    note: qsTr("MaxOS looks at your graphics card, processor and memory and sets games up for them.")
    property var all: ({ devices: [], games: { card_name: "", direct3d: {}, limits: [], cards: [] } })
    readonly property var games: all.games
    readonly property var better: all.devices.find(d => d.offer && d.kind === "graphics")
    function read(output) { try { all = JSON.parse(output) } catch (e) {} }
    component Can: Row {
        id: can
        property string text
        property string note
        property int level: 0 // 2 yes, 1 partly, 0 no
        spacing: 9
        Icon { anchors.verticalCenter: parent.verticalCenter; name: can.level === 2 ? "ui:check-circle" : can.level === 1 ? "ui:info" : "ui:close"; size: 18; color: can.level === 2 ? Theme.good : can.level === 1 ? Theme.warn : Theme.textDim }
        Column {
            anchors.verticalCenter: parent.verticalCenter
            Txt { text: can.text; strong: true }
            Txt { text: can.note; dim: true; px: Theme.fontSize - 1 }
        }
    }
    SetGroup {
        Item {
            width: parent.width
            height: facts.y + facts.implicitHeight + 24
            Icon { id: mark; x: 24; y: 26; name: "ui:gamepad"; size: 40; color: Theme.accent }
            Column {
                id: head
                anchors { left: mark.right; leftMargin: 22; right: parent.right; rightMargin: 22; verticalCenter: mark.verticalCenter }
                spacing: 3
                Txt { width: parent.width; text: root.games.card_name || (look.running ? qsTr("Looking at this computer…") : qsTr("No graphics card for games")); strong: true; px: Theme.fontSize + 6 }
                Txt { width: parent.width; visible: root.games.card_name !== ""; dim: true; text: qsTr("Games use this graphics card") }
            }
            Column {
                id: facts
                x: 24
                y: mark.y + mark.height + 24
                width: parent.width - 48
                spacing: 16
                Flow {
                    width: parent.width
                    spacing: 34
                    visible: root.games.card_name !== ""
                    Can { text: qsTr("DirectX 8 to 11"); level: root.games.direct3d["11"] === "opengl" ? 1 : 2; note: root.games.direct3d["11"] === "opengl" ? qsTr("Older games") : root.games.direct3d["11"] === "dxvk1" ? qsTr("With the version for older cards") : qsTr("Works") }
                    Can { text: qsTr("DirectX 12"); level: root.games.direct3d["12"] === "vkd3d-proton" ? 2 : root.games.direct3d["12"] === "vkd3d" ? 1 : 0; note: level === 2 ? qsTr("Works") : level === 1 ? qsTr("Simple programs only") : qsTr("Not with this card") }
                    Can { text: "Vulkan"; level: root.games.direct3d["11"] === "opengl" ? 0 : 2; note: level ? qsTr("Works") : qsTr("Not with this card") }
                    Can { text: "OpenGL"; level: 2; note: qsTr("Works") }
                }
                Repeater {
                    model: root.games.limits
                    Row {
                        id: limit
                        required property string modelData
                        width: parent.width
                        spacing: 10
                        Icon { name: "ui:info"; size: 17; y: 2; color: Theme.textDim }
                        Txt { width: parent.width - 27; text: limit.modelData; dim: true; wrapMode: Text.WordWrap; elide: Text.ElideNone }
                    }
                }
            }
        }
        SetLink { visible: !!root.better; height: visible ? implicitHeight : 0; page: "drivers"; icon: "ui:arrow-up"; title: qsTr("A faster driver is available"); note: root.better?.text ?? "" }
    }
    SetGroup {
        title: qsTr("While you play")
        note: qsTr("Applies as soon as a game fills the screen. Notifications wait until you are done.")
        SetChoice {
            visible: root.games.cards.length > 1
            height: visible ? implicitHeight : 0
            pref: "games.card"
            def: "auto"
            icon: "ui:gpu"
            title: qsTr("Graphics card for games")
            note: qsTr("This computer has more than one")
            room: 300
            options: [{ value: "auto", text: qsTr("Let MaxOS choose") }, ...root.games.cards.map(c => ({ value: c.slot, text: c.name }))]
            onChosen: again.start()
        }
        SetSwitch { pref: "games.power"; def: true; icon: "ui:bolt"; title: qsTr("Full power"); note: Power.hasBattery ? qsTr("Only while the computer is plugged in") : qsTr("The computer goes back to its normal mode after the game") }
        SetSwitch { pref: "games.priority"; def: true; icon: "ui:activity"; title: qsTr("Games go first"); note: qsTr("Other programs get less of the processor and the disk while a game needs them") }
        SetSwitch { pref: "display.adaptiveSync"; def: true; icon: "ui:monitor"; title: qsTr("Variable refresh rate"); note: qsTr("Smoother pictures on displays that can do it") }
        SetSwitch { pref: "display.tearing"; icon: "ui:mouse"; title: qsTr("Fastest reaction"); note: qsTr("Shows every picture at once. Fast movements can look torn.") }
        Line {
            icon: "ui:gauge"
            title: qsTr("Show frames per second")
            note: fps.running ? qsTr("Getting the program that shows them…") : qsTr("In the corner of every game, from its next start")
            Toggle {
                anchors.verticalCenter: parent.verticalCenter
                label: qsTr("Show frames per second")
                enabled: !fps.running
                on: fps.running || (Prefs.revision, !!Prefs.get("games.overlay", false))
                // The program that draws them comes with the first use
                onToggled: v => v ? fps.run(["sh", "-c", "command -v mangohud >/dev/null || exec app install --yes --quiet mangohud"]) : Prefs.set("games.overlay", false)
            }
        }
    }
    SetGroup {
        title: qsTr("Get games")
        Repeater {
            model: [
                { id: "com.valvesoftware.Steam", name: "Steam", note: qsTr("Your Steam library with most Windows games") },
                { id: "com.heroicgameslauncher.hgl", name: "Heroic", note: qsTr("Games from Epic, GOG and Amazon") },
                { id: "net.lutris.Lutris", name: "Lutris", note: qsTr("Games from discs, other stores and old consoles") }
            ]
            Line {
                id: shop
                required property var modelData
                readonly property bool here: { Apps.revision; return !!Apps.info(modelData.id).id }
                icon: "ui:store"
                title: modelData.name
                note: modelData.note
                Btn { text: shop.here ? qsTr("Open") : qsTr("Get"); kind: shop.here ? "normal" : "primary"; onClicked: shop.here ? Apps.launch(shop.modelData.id) : Apps.run(["maxos-store", shop.modelData.id]) }
            }
        }
        Line { icon: "ui:windows-app"; title: qsTr("Games on a disc or as a download"); note: qsTr("Double-click the setup file in Files. MaxOS installs it like any Windows program.") }
        SetLink { page: "bluetooth"; icon: "ui:gamepad"; title: qsTr("Controllers"); note: qsTr("Plug them in, or pair them over Bluetooth. Xbox, PlayStation, Nintendo and Steam controllers work without setup.") }
    }
    Timer { id: again; interval: 400; onTriggered: look.run() }
    Job { id: fps; onFinished: (code, output, error) => { if (code === 0) { Prefs.set("games.overlay", true) } else { bad.text = error || output; bad.open() } } }
    Ask { id: bad; title: qsTr("The display of frames per second could not be installed"); cancel: "" }
    Job { id: look; auto: true; command: ["maxos-drivers", "--json"]; onFinished: (code, output) => root.read(output) }
}
