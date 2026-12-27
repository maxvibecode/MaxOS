import QtQuick
import MaxOS

Flyout {
    id: root
    name: "emoji"
    align: "end"
    panelWidth: 392
    panelHeight: 470
    property int group: 0
    property bool symbols: false
    property var found: []
    readonly property var recent: (Prefs.revision, Prefs.get("emoji.recent", []))
    readonly property var groups: ["😀", "👋", "🐻", "🍔", "✈️", "⚽", "💡", "❤️", "🏁"]
    // Characters that are hard to find on a keyboard
    readonly property var characters: "– — … • · “ ” ‘ ’ « » ¿ ¡ § ¶ † ‡ © ® ™ ° № ← → ↑ ↓ ↔ ⇒ ⇐ ⇔ ± × ÷ ≈ ≠ ≤ ≥ ∞ √ ∑ ∏ ∫ ∂ ∆ π µ Ω α β γ δ ε θ λ σ φ ψ ½ ⅓ ¼ ¾ ⅔ ⅛ ¹ ² ³ ⁿ € £ ¥ ¢ ₹ ₽ ₩ ₿ ä ö ü ß é è ê ë à â á å æ ç ñ ó ô ø œ ú ù û š ž ł đ ð þ ✓ ✗ ★ ☆ ♥ ♦ ♣ ♠ ♪ ♫ ☀ ☁ ☂ ☎ ✉ ✎ ✂ ■ □ ▲ △ ● ○ ◆ ◇".split(" ")
    onOpening: { field.text = ""; refresh(); field.take() }
    onOpenNowChanged: if (!openNow) found = []
    function refresh() {
        if (field.text !== "")
            found = Emoji.find(-1, field.text)
        else if (symbols)
            found = characters.map(c => ({ text: c, name: "" }))
        else
            found = Emoji.find(group)
        grid.currentIndex = 0
        grid.positionViewAtBeginning()
    }
    function use(text, stay) {
        Prefs.set("emoji.recent", [text, ...recent.filter(e => e !== text)].slice(0, 9))
        if (!stay)
            Ctl.close()
        later.text = text
        later.start()
    }
    Timer { id: later; property string text; interval: 160; onTriggered: Typist.type(text) }
    Field {
        id: field
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 }
        icon: "ui:search"
        hint: qsTr("Search emoji")
        clearable: true
        onEdited: root.refresh()
        onAccepted: if (root.found.length > 0) root.use(root.found[Math.max(0, grid.currentIndex)].text)
        input.Keys.onDownPressed: grid.moveCurrentIndexDown()
        input.Keys.onUpPressed: grid.moveCurrentIndexUp()
        input.Keys.onLeftPressed: event => { if (text === "") grid.moveCurrentIndexLeft(); else event.accepted = false }
        input.Keys.onRightPressed: event => { if (text === "") grid.moveCurrentIndexRight(); else event.accepted = false }
    }
    Row {
        id: tabs
        anchors { left: parent.left; leftMargin: 12; top: field.bottom; topMargin: 10 }
        Repeater {
            model: [...root.groups, "Ω"]
            Tap {
                id: tab
                required property int index
                required property string modelData
                readonly property bool on: field.text === "" && (index === root.groups.length ? root.symbols : !root.symbols && root.group === index)
                width: 36.8
                height: 34
                focusable: false
                onClicked: { field.text = ""; root.symbols = index === root.groups.length; if (!root.symbols) root.group = index; root.refresh() }
                Rectangle { anchors.fill: parent; anchors.margins: 1; radius: Theme.radiusS; color: tab.on ? Theme.cardHover : tab.hovered ? Theme.card : "transparent" }
                Txt { anchors.centerIn: parent; text: tab.modelData; px: 16; font.family: tab.modelData === "Ω" ? Theme.font : "Noto Color Emoji"; opacity: tab.on || tab.hovered ? 1 : 0.7 }
                Rectangle { visible: tab.on; anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter } width: 16; height: 3; radius: 1.5; color: Theme.accent }
            }
        }
    }
    Row {
        id: last
        visible: root.recent.length > 0 && field.text === ""
        height: visible ? 40 : 0
        anchors { left: parent.left; leftMargin: 14; top: tabs.bottom; topMargin: 6 }
        Repeater {
            model: root.recent
            Tap {
                id: used
                required property string modelData
                width: 40; height: 40
                focusable: false
                onClicked: root.use(modelData)
                Rectangle { anchors.fill: parent; radius: Theme.radiusS; color: used.hovered ? Theme.cardHover : "transparent" }
                Txt { anchors.centerIn: parent; text: used.modelData; px: 22; font.family: "Noto Color Emoji" }
            }
        }
    }
    Rectangle { id: rule; anchors { left: parent.left; right: parent.right; top: last.bottom; topMargin: 4; leftMargin: 16; rightMargin: 16 } height: 1; color: Theme.line }
    GridView {
        id: grid
        anchors { left: parent.left; right: parent.right; top: rule.bottom; bottom: caption.top; leftMargin: 14; rightMargin: 14; topMargin: 6 }
        clip: true
        cellWidth: 40
        cellHeight: 40
        model: root.found
        boundsBehavior: Flickable.StopAtBounds
        pixelAligned: true
        cacheBuffer: 80
        delegate: Tap {
            id: cell
            required property var modelData
            required property int index
            width: 40; height: 40
            focusable: false
            label: modelData.name
            buttons: Qt.LeftButton | Qt.RightButton
            onClicked: root.use(modelData.text)
            onRightClicked: root.use(modelData.text, true)
            onHoveredChanged: if (hovered) grid.currentIndex = index
            Rectangle { anchors.fill: parent; radius: Theme.radiusS; color: cell.GridView.isCurrentItem ? Theme.cardHover : "transparent" }
            Txt { anchors.centerIn: parent; text: cell.modelData.text; px: 24; font.family: root.symbols && field.text === "" ? Theme.font : "Noto Color Emoji" }
        }
        Wheel { view: grid }
        ScrollMark { parent: grid; view: grid }
    }
    Txt {
        id: caption
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 16; bottomMargin: 10 }
        height: 24
        dim: true
        px: Theme.fontSize - 1
        text: root.found.length === 0 && field.text !== "" ? qsTr("Nothing found") : root.found[grid.currentIndex]?.name ?? ""
    }
}
