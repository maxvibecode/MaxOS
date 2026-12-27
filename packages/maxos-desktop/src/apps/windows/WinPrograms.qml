import QtQuick
import MaxOS

// Windows programs that run in the Windows layer
SetPage {
    id: root
    title: qsTr("Windows programs")
    note: qsTr("Double-click an .exe or .msi file to install or start it. The programs then are in the Start menu like all others.")
    property var programs: null
    heading: [
        Btn { icon: "ui:folder-open"; text: qsTr("Open a file"); onClicked: picker.open() },
        Btn { kind: "primary"; icon: "ui:store"; text: qsTr("Find more"); onClicked: Apps.launch("org.maxos.Store") }
    ]
    FilePicker { id: picker; title: qsTr("Install or start a Windows program"); acceptText: qsTr("Open"); filters: [qsTr("Windows programs") + "|*.exe *.msi *.zip *.bat"]; onPicked: file => Apps.run(["maxos-wine", "open", file]) }
    Job { id: list; command: ["maxos-wine", "apps", "--json"]; auto: true; onFinished: (code, output) => { try { root.programs = JSON.parse(output) } catch (e) { root.programs = root.programs ?? [] } } }
    Connections { target: Apps; function onChanged() { again.restart() } }
    Timer { id: again; interval: 700; onTriggered: list.run() }

    SetGroup {
        visible: root.programs !== null && root.programs.length > 0
        Repeater {
            model: root.programs ?? []
            Item {
                id: row
                required property var modelData
                readonly property var entry: modelData.entries?.[0] ?? null
                width: parent.width
                height: 64
                Icon { id: mark; x: 16; anchors.verticalCenter: parent.verticalCenter; name: row.modelData.icon; fallback: "org.maxos.WindowsApps"; size: 36 }
                Column {
                    anchors { left: mark.right; leftMargin: 15; right: tools.left; rightMargin: 14; verticalCenter: parent.verticalCenter }
                    spacing: 2
                    Txt { width: parent.width; text: row.modelData.name; font.weight: Font.Medium }
                    Txt { width: parent.width; text: [row.modelData.developer, row.modelData.version].filter(t => t).join(" · "); dim: true; px: Theme.fontSize - 1 }
                }
                Row {
                    id: tools
                    anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter }
                    spacing: 4
                    Btn { visible: row.entry !== null; text: qsTr("Open"); onClicked: Apps.launch(row.entry.id) }
                    Btn {
                        id: dots
                        kind: "subtle"
                        icon: "ui:more"
                        tip: qsTr("More")
                        onClicked: more.openUnder(dots, [
                            ...(row.modelData.entries ?? []).slice(1).map(e => ({ text: e.name, icon: e.icon, action: () => Apps.launch(e.id) })),
                            row.modelData.entries?.length > 1 ? { separator: true } : null,
                            row.entry ? { text: qsTr("How it runs"), icon: "ui:sliders", action: () => how.show(row.modelData) } : null,
                            row.modelData.folder ? { text: qsTr("Open its folder"), icon: "ui:folder-open", action: () => Apps.run(["maxos-open", row.modelData.folder]) } : null,
                            row.modelData.homepage ? { text: qsTr("Website"), icon: "ui:external", action: () => Apps.open(row.modelData.homepage) } : null,
                            { separator: true },
                            { text: qsTr("Remove"), icon: "ui:trash", danger: true, action: () => { gone.app = row.modelData; gone.open() } }])
                    }
                }
                Rectangle { visible: row.y + row.height < row.parent.height - 2; anchors { bottom: parent.bottom; left: parent.left; right: parent.right; leftMargin: 68; rightMargin: 16 } height: 1; color: Theme.line; opacity: 0.6 }
            }
        }
    }
    Card {
        visible: root.programs !== null && root.programs.length === 0
        width: parent.width
        pad: 30
        spacing: 9
        Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "org.maxos.WindowsApps"; size: 72 }
        Item { width: 1; height: 4 }
        Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: qsTr("No Windows programs yet"); px: Theme.fontSize + 5; strong: true }
        Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: qsTr("Download a setup file from its maker and double-click it, or look for the program in the App Store. Many programs also have a version for Linux, which is the better choice."); dim: true; wrapMode: Text.WordWrap; elide: Text.ElideNone }
    }
    Menu { id: more }
    Ask {
        id: how
        property var app: null
        property string graphics: "auto"
        property string version: "auto"
        function show(what) {
            app = what
            graphics = version = "auto"
            now.run(["maxos-wine", "settings", "--json", what.id])
            open()
        }
        icon: "ui:sliders"
        title: qsTr("How %1 runs").arg(app?.name ?? "")
        text: qsTr("Change this when a program looks wrong or doesn't start.")
        accept: qsTr("Save")
        cardWidth: 540
        onAccepted: change.run(["maxos-wine", "set", app.id, "graphics=" + graphics, "version=" + version])
        Column {
            width: parent.width
            spacing: 14
            Txt { text: qsTr("Graphics"); font.weight: Font.Medium }
            Segments { value: how.graphics; options: [{ value: "auto", text: qsTr("Automatic") }, { value: "vulkan", text: qsTr("Vulkan, fast") }, { value: "opengl", text: qsTr("OpenGL, for old graphics") }]; onChosen: v => how.graphics = v }
            Txt { text: qsTr("The program sees"); font.weight: Font.Medium }
            Segments { value: how.version; options: [{ value: "auto", text: qsTr("Automatic") }, { value: "win7", text: "Windows 7" }, { value: "win81", text: "8.1" }, { value: "win10", text: "10" }, { value: "win11", text: "11" }]; onChosen: v => how.version = v }
        }
        Job { id: now; onFinished: (code, output) => { try { const s = JSON.parse(output); how.graphics = s.graphics; how.version = s.version } catch (e) {} } }
        Job { id: change }
    }
    Ask {
        id: gone
        property var app: null
        icon: "ui:trash"
        danger: true
        stays: true
        title: qsTr("Remove %1?").arg(app?.name ?? "")
        text: qsTr("Its own uninstaller does the work and may ask you something.")
        accept: qsTr("Remove")
        onAccepted: { busy = true; remove.run(["maxos-wine", "uninstall", app.id]) }
        Job { id: remove; onFinished: (code, output, error) => { gone.busy = false; list.run(); if (code === 0) gone.close(); else gone.error = error || qsTr("The program could not be removed.") } }
    }
}
