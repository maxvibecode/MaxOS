import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Colors and glass")
    readonly property var swatches: ["#7aa2ff", "#5cc8ff", "#4fd6c5", "#5fd38d", "#b5d65c", "#ffcf5c", "#ff9f5c", "#ff7a7a", "#ff7ab8", "#d58cff", "#b48cff", "#9aa7c7"]
    component Swatches: Row {
        id: swatches
        property string look
        readonly property color now: Setup.read(look, "", "#7aa2ff")
        spacing: 7
        Repeater {
            model: root.swatches
            Tap {
                id: dot
                required property string modelData
                readonly property bool on: swatches.now == Qt.color(modelData)
                width: 27
                height: 27
                label: modelData
                ringRadius: 14
                onClicked: Theme.set(swatches.look, modelData)
                Rectangle { anchors.centerIn: parent; width: dot.hovered || dot.on ? 27 : 23; height: width; radius: width / 2; color: dot.modelData; border { width: 1; color: Theme.line } }
                Icon { visible: dot.on; anchors.centerIn: parent; name: "ui:check"; size: 15; color: "#10131c" }
            }
        }
        Btn { implicitHeight: 30; icon: "ui:palette"; tip: qsTr("Any color"); onClicked: { picker.look = swatches.look; wheel.take(swatches.now); picker.open() } }
    }
    SetGroup {
        SetSegments { look: "mode"; icon: Theme.dark ? "ui:moon" : "ui:sun"; title: qsTr("Mode"); note: qsTr("For MaxOS and for apps that follow it"); options: [{ value: "dark", text: qsTr("Dark"), icon: "ui:moon" }, { value: "light", text: qsTr("Light"), icon: "ui:sun" }] }
        Line { icon: "ui:brush"; title: qsTr("Accent color"); note: qsTr("Buttons, highlights and links"); Swatches { look: "colors.accent" } }
        Line { icon: "ui:sparkles"; title: qsTr("Second color"); note: qsTr("Used in gradients"); Swatches { look: "colors.accent2" } }
        Line {
            icon: "ui:palette"
            title: qsTr("Tint of the glass")
            note: qsTr("The color below all windows and panels")
            Repeater {
                model: Theme.dark ? ["", "#12141c", "#0b1020", "#0f1a1c", "#1a1220", "#201412", "#101010"] : ["", "#f3f5fb", "#eef3ff", "#eefaf5", "#faf0fb", "#fdf4ec", "#ffffff"]
                Tap {
                    id: tint
                    required property string modelData
                    readonly property bool on: Setup.read("colors.base", "", "") === modelData
                    width: 30
                    height: 30
                    label: modelData === "" ? qsTr("Standard") : modelData
                    tip: modelData === "" ? qsTr("Standard") : ""
                    ringRadius: Theme.radiusS
                    onClicked: Theme.set("colors.base", modelData)
                    Rectangle { anchors { fill: parent; margins: 2 } radius: Theme.radiusS; color: tint.modelData === "" ? Theme.solid : tint.modelData; border { width: tint.on ? 2 : 1; color: tint.on ? Theme.accent : Theme.line } Txt { visible: tint.modelData === ""; anchors.centerIn: parent; text: "A"; px: 11; dim: true } }
                }
            }
            Btn { implicitHeight: 30; icon: "ui:palette"; tip: qsTr("Any color"); onClicked: { picker.look = "colors.base"; wheel.take(Theme.solid); picker.open() } }
        }
    }
    SetGroup {
        title: qsTr("Glass")
        note: Theme.profile === "lite" ? qsTr("Lite mode has no glass, to stay quick on this computer. Choose another profile under Performance to use it.") : ""
        SetChoice {
            look: "glass.blur"
            def: "auto"
            icon: "ui:sparkles"
            title: qsTr("Blur")
            note: qsTr("Live blur also shows windows behind the glass and needs more of the graphics card")
            usable: Theme.profile !== "lite"
            options: [{ value: "auto", text: qsTr("Automatic") }, { value: "full", text: qsTr("Live") }, { value: "wallpaper", text: qsTr("Wallpaper only") }, { value: "off", text: qsTr("Off") }]
        }
        SetBar { look: "glass.opacity"; factor: -100; def: 0.58; from: -100; to: 0; icon: "ui:eye"; title: qsTr("Transparency"); note: qsTr("Text stays readable over any wallpaper"); low: qsTr("Solid"); high: qsTr("Clear") }
        SetBar { look: "glass.strength"; def: 100; icon: "ui:gauge"; title: qsTr("Blur strength"); low: qsTr("Light"); high: qsTr("Strong") }
        SetBar { look: "glass.saturation"; def: 1.4; factor: 100; from: 50; to: 220; icon: "ui:palette"; title: qsTr("Color behind the glass"); low: qsTr("Pale"); high: qsTr("Vivid") }
        SetBar { look: "glass.noise"; def: 0.015; factor: 1000; from: 0; to: 60; icon: "ui:image"; title: qsTr("Grain"); low: qsTr("Smooth"); high: qsTr("Frosted") }
    }
    SetGroup {
        title: qsTr("Shape")
        SetBar { look: "corners"; def: 12; from: 0; to: 22; icon: "ui:maximize"; title: qsTr("Rounded corners"); low: qsTr("Square"); high: qsTr("Round") }
        SetBar { look: "shadow.size"; def: 40; from: 0; to: 80; icon: "ui:windows"; title: qsTr("Shadow size"); low: qsTr("None"); high: qsTr("Large") }
        SetBar { look: "shadow.opacity"; def: 0.5; factor: 100; icon: "ui:moon"; title: qsTr("Shadow darkness"); low: qsTr("Soft"); high: qsTr("Dark") }
    }
    Ask {
        id: picker
        property string look
        title: qsTr("Choose a color")
        accept: qsTr("Done")
        cancel: ""
        cardWidth: 340
        ColorPick { id: wheel; width: parent.width; onChanged: c => { later.value = String(c); if (!later.running) later.start() } }
        Timer { id: later; property string value; interval: 60; onTriggered: Theme.set(picker.look, value) }
    }
}
