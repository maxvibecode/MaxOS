import QtQuick
import MaxOS

Item {
    id: root
    readonly property string hint: qsTr("MaxOS's own screens are in English for now. Other programs, dates and numbers use your language.")
    property var languages: Region.languages()
    property var keyboards: Region.keyboards()
    readonly property var wanted: ["en_US.UTF-8", "en_GB.UTF-8", "de_DE.UTF-8", "es_ES.UTF-8", "fr_FR.UTF-8", "it_IT.UTF-8", "pt_BR.UTF-8", "pl_PL.UTF-8", "nl_NL.UTF-8", "tr_TR.UTF-8", "ru_RU.UTF-8", "uk_UA.UTF-8", "ja_JP.UTF-8", "zh_CN.UTF-8", "ko_KR.UTF-8", "ar_EG.UTF-8", "hi_IN.UTF-8"]
    function matches(item, words) { return words.every(w => (item.text + " " + (item.english ?? "")).toLowerCase().includes(w)) }
    readonly property var shownLanguages: {
        const words = findLanguage.text.toLowerCase().split(" ").filter(w => w)
        if (words.length)
            return languages.filter(l => matches(l, words)).sort((a, b) => b.main - a.main)
        const first = wanted.map(v => languages.find(l => l.value === v)).filter((l, i, all) => l && all.indexOf(l) === i)
        return first.concat(languages.filter(l => !first.includes(l)))
    }
    readonly property var shownKeyboards: {
        const words = findKeyboard.text.toLowerCase().split(" ").filter(w => w)
        return words.length ? keyboards.filter(k => matches(k, words)) : keyboards
    }
    function pickLanguage(value) {
        const zone = Region.zoneFor(value)
        if (Region.timezone === "Etc/UTC" && zone !== "")
            InstallPlan.timezone = zone
        InstallPlan.language = value
        pickKeyboard(Region.keyboardFor(value))
    }
    signal done()
    // Enter takes the first match, and goes on when nothing is typed
    function choose(field, list, pick) {
        if (field.text === "") {
            done()
        } else if (list.length) {
            pick(list[0].value)
            field.text = ""
        }
    }
    function pickKeyboard(value) {
        InstallPlan.keyboard = value
        Prefs.set("keyboard.layouts", [value])
    }
    Txt { id: title; x: 32; y: 28; text: qsTr("Welcome to MaxOS"); px: 26; font.weight: Font.DemiBold }
    Txt { id: note; anchors { left: title.left; top: title.bottom; topMargin: 6 } text: qsTr("Which language and keyboard do you use?"); dim: true; px: Theme.fontSize + 1 }
    component Picker: ListView {
        id: list
        property var value
        signal chosen(string value)
        function show() {
            const at = model.findIndex(m => m.value === value)
            if (at >= 0)
                positionViewAtIndex(at, ListView.Contain)
        }
        onValueChanged: Qt.callLater(show)
        onModelChanged: Qt.callLater(show)
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        pixelAligned: true
        delegate: Tap {
            id: row
            required property var modelData
            readonly property bool on: modelData.value === list.value
            width: list.width
            height: 40
            label: modelData.text
            onClicked: list.chosen(modelData.value)
            Rectangle { anchors { fill: parent; topMargin: 1; bottomMargin: 1 } radius: Theme.radiusM; color: row.on ? Theme.alpha(Theme.accent, 0.2) : row.hovered ? Theme.cardHover : "transparent" }
            Txt { anchors { left: parent.left; leftMargin: 14; right: tick.left; rightMargin: 6; verticalCenter: parent.verticalCenter } text: row.modelData.text; font.weight: row.on ? Font.DemiBold : Font.Normal }
            Icon { id: tick; anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter } name: "ui:check"; size: 17; color: Theme.accent; visible: row.on }
        }
        Wheel { view: list }
        ScrollMark { parent: list; view: list }
        Txt { anchors.centerIn: parent; visible: list.count === 0; text: qsTr("Nothing found"); dim: true }
    }
    Row {
        anchors { left: parent.left; right: parent.right; top: note.bottom; bottom: parent.bottom; margins: 32; topMargin: 22; bottomMargin: 20 }
        spacing: 22
        Column {
            width: (parent.width - 22) / 2
            height: parent.height
            spacing: 10
            Field { id: findLanguage; width: parent.width; icon: "ui:language"; hint: qsTr("Find your language"); clearable: true; onAccepted: root.choose(this, root.shownLanguages, root.pickLanguage) }
            Card {
                width: parent.width
                height: parent.height - findLanguage.height - 10
                Picker { width: parent.width - 12; x: 6; y: 6; height: parent.parent.height - 12; model: root.shownLanguages; value: InstallPlan.language; onChosen: v => root.pickLanguage(v) }
            }
        }
        Column {
            width: (parent.width - 22) / 2
            height: parent.height
            spacing: 10
            Field { id: findKeyboard; width: parent.width; icon: "ui:keyboard"; hint: qsTr("Find your keyboard"); clearable: true; onAccepted: root.choose(this, root.shownKeyboards, root.pickKeyboard) }
            Card {
                width: parent.width
                height: parent.height - findKeyboard.height - test.height - 20
                Picker { width: parent.width - 12; x: 6; y: 6; height: parent.parent.height - 12; model: root.shownKeyboards; value: InstallPlan.keyboard; onChosen: v => root.pickKeyboard(v) }
            }
            Field { id: test; width: parent.width; icon: "ui:edit"; hint: qsTr("Type here to try the keyboard") }
        }
    }
    function begin() { findLanguage.take() }
}
