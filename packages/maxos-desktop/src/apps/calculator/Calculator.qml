import QtQuick
import MaxOS

AppFrame {
    id: root
    title: qsTr("Calculator")
    width: mode === "science" ? 560 : 360
    height: 580
    minimumWidth: 320
    minimumHeight: 460
    property string mode: Prefs.get("calculator.mode", "simple")
    property bool degrees: Prefs.get("calculator.degrees", true)
    property var memory: []
    property bool fresh: false // the next digit starts over
    readonly property var answer: entry.text === "" ? null : Calc.evaluate(entry.text, degrees)
    function setMode(what) { mode = what; Prefs.set("calculator.mode", what); entry.forceActiveFocus() }
    function opened(args) { if (args.length && args[0]) entry.text = args.join(" ") }
    Component.onCompleted: { opened(startArguments); entry.forceActiveFocus() }
    function put(t) {
        if (fresh && /^[0-9.(a-zπ√]/i.test(t))
            entry.text = ""
        fresh = false
        entry.insert(entry.cursorPosition, t)
        entry.forceActiveFocus()
    }
    function equals() {
        const a = answer
        if (!a || !a.ok)
            return
        memory = [{ text: entry.text, result: a.text, plain: a.plain }, ...memory].slice(0, 50)
        entry.text = a.plain
        entry.cursorPosition = entry.text.length
        fresh = true
    }
    function press(k) {
        if (k === "=") equals()
        else if (k === "C") { entry.text = ""; fresh = false }
        else if (k === "⌫") { if (entry.cursorPosition > 0) entry.remove(entry.cursorPosition - 1, entry.cursorPosition) }
        else if (k === "±") entry.text = entry.text.startsWith("-(") && entry.text.endsWith(")") ? entry.text.slice(2, -1) : entry.text === "" ? "-" : "-(" + entry.text + ")"
        else if (k === "1/x") entry.text = "1/(" + entry.text + ")"
        else if (k === "x²") put("^2")
        else if (k === "xʸ") put("^")
        else if (["sin", "cos", "tan", "asin", "acos", "atan", "ln", "log", "√", "abs"].includes(k)) put(k === "√" ? "sqrt(" : k + "(")
        else put(k)
    }
    Row {
        id: tabs
        x: 12
        y: 12
        spacing: 8
        Segments { value: root.mode; options: [{ value: "simple", text: qsTr("Standard") }, { value: "science", text: qsTr("Science") }, { value: "units", text: qsTr("Units") }]; onChosen: v => root.setMode(v) }
    }
    Btn { anchors { right: parent.right; rightMargin: 12; verticalCenter: tabs.verticalCenter } kind: "subtle"; icon: "ui:history"; tip: qsTr("Earlier results"); checked: past.shown; onClicked: past.shown = !past.shown }

    Item {
        id: calc
        visible: root.mode !== "units"
        anchors { fill: parent; topMargin: 58; margins: 12 }
        // What was typed, and the result below it
        TextInput {
            id: entry
            anchors { left: parent.left; right: parent.right; rightMargin: 6 }
            y: 6
            height: 40
            horizontalAlignment: Text.AlignRight
            verticalAlignment: Text.AlignVCenter
            clip: true
            color: Theme.textDim
            selectionColor: Theme.accent
            selectedTextColor: Theme.onAccent
            font { family: Theme.font; pixelSize: Theme.fontSize + 6 }
            renderType: Text.NativeRendering
            selectByMouse: true
            validator: RegularExpressionValidator { regularExpression: /[^\n]*/ }
            Accessible.name: qsTr("Sum")
            onTextEdited: root.fresh = false
            Keys.onPressed: event => {
                if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.text === "=") { root.equals(); event.accepted = true }
                else if (event.key === Qt.Key_Escape) { text = ""; event.accepted = true }
                else if (root.fresh && /^[0-9.]$/.test(event.text)) { text = ""; root.fresh = false }
                else root.fresh = false
            }
            cursorDelegate: Rectangle { width: 2; color: Theme.accent; visible: entry.activeFocus }
        }
        Txt {
            id: result
            anchors { left: parent.left; right: parent.right; rightMargin: 6; top: entry.bottom }
            height: 64
            horizontalAlignment: Text.AlignRight
            readonly property bool good: !!root.answer && root.answer.ok
            text: root.answer === null ? "0" : good ? root.answer.text : "…"
            color: root.answer !== null && !good ? Theme.textFaint : Theme.text
            fontSizeMode: Text.HorizontalFit
            minimumPixelSize: 16
            font { weight: Font.DemiBold; pixelSize: 46; features: { "tnum": 1 } }
        }
        Grid {
            id: pad
            anchors { left: parent.left; right: parent.right; top: result.bottom; topMargin: 12; bottom: parent.bottom }
            readonly property var simple: ["C", "(", ")", "÷", "7", "8", "9", "×", "4", "5", "6", "-", "1", "2", "3", "+", "±", "0", ".", "="]
            readonly property var science: ["sin", "cos", "tan", "C", "(", ")", "÷", "asin", "acos", "atan", "7", "8", "9", "×", "ln", "log", "√", "4", "5", "6", "-", "x²", "xʸ", "1/x", "1", "2", "3", "+", "π", "e", "%", "±", "0", ".", "="]
            readonly property var keys: root.mode === "science" ? science : simple
            columns: root.mode === "science" ? 7 : 4
            spacing: 6
            Repeater {
                model: pad.keys
                Tap {
                    id: key
                    required property string modelData
                    readonly property bool digit: /^[0-9.±]$/.test(modelData)
                    readonly property bool main: modelData === "="
                    width: (pad.width - pad.spacing * (pad.columns - 1)) / pad.columns
                    height: (pad.height - pad.spacing * 4) / 5
                    label: modelData
                    focusable: false
                    onClicked: root.press(modelData)
                    Rectangle {
                        anchors.fill: parent
                        radius: Theme.radiusM
                        color: key.main ? (key.pressed ? Qt.darker(Theme.accent, 1.15) : key.hovered ? Qt.lighter(Theme.accent, 1.1) : Theme.accent) : key.pressed ? Theme.cardPressed : key.hovered ? Theme.cardHover : key.digit ? Theme.card : Theme.field
                        border { width: key.main ? 0 : 1; color: Theme.line }
                    }
                    Txt { anchors.centerIn: parent; text: key.modelData === "." ? Qt.locale().decimalPoint : key.modelData; px: key.modelData.length > 2 ? 16 : key.digit ? 21 : 20; font.weight: key.digit ? Font.DemiBold : Font.Medium; color: key.main ? Theme.onAccent : /^[÷×+\-]$/.test(key.modelData) ? Theme.accent : Theme.text }
                }
            }
        }
        Row {
            visible: root.mode === "science"
            anchors { left: parent.left; bottom: pad.top; bottomMargin: 10 }
            Segments { implicitHeight: 28; value: root.degrees; options: [{ value: true, text: qsTr("Degrees") }, { value: false, text: qsTr("Radians") }]; onChosen: v => { root.degrees = v; Prefs.set("calculator.degrees", v) } }
        }
    }

    Item {
        id: units
        visible: root.mode === "units"
        anchors { fill: parent; topMargin: 62; margins: 16 }
        property string kind: "Length"
        readonly property var list: Calc.units(kind)
        // What people look up most often
        readonly property var usual: ({ Length: ["cm", "in"], Weight: ["kg", "lb"], Temperature: ["C", "F"], Volume: ["l", "gal"], Area: ["m2", "ft2"], Speed: ["km/h", "mph"], Time: ["h", "min"], Data: ["GB", "GiB"], Energy: ["kWh", "kJ"], Power: ["kW", "hp"], Pressure: ["bar", "psi"], Angle: ["deg", "rad"] })
        property string from: usual[kind][0]
        property string to: usual[kind][1]
        onKindChanged: { from = usual[kind][0]; to = usual[kind][1] }
        readonly property var names: ({ Length: qsTr("Length"), Weight: qsTr("Weight"), Temperature: qsTr("Temperature"), Area: qsTr("Area"), Volume: qsTr("Volume"), Speed: qsTr("Speed"), Time: qsTr("Time"), Data: qsTr("Data"), Energy: qsTr("Energy"), Power: qsTr("Power"), Pressure: qsTr("Pressure"), Angle: qsTr("Angle") })
        function number(t) { return Number(t.replace(/\s/g, "").replace(",", ".")) }
        Column {
            width: parent.width
            spacing: 14
            Choice { width: parent.width; value: units.kind; options: Calc.kinds().map(k => ({ value: k, text: units.names[k] ?? k })); onChosen: v => units.kind = v }
            Card {
                width: parent.width
                pad: 14
                spacing: 10
                Field { id: amount; width: parent.width; text: "1"; px: Theme.fontSize + 10; input.inputMethodHints: Qt.ImhFormattedNumbersOnly }
                Choice { width: parent.width; value: units.from; options: units.list; onChosen: v => units.from = v }
            }
            Btn { anchors.horizontalCenter: parent.horizontalCenter; icon: "ui:sort"; text: qsTr("Swap"); onClicked: { const a = units.from; units.from = units.to; units.to = a } }
            Card {
                width: parent.width
                pad: 14
                spacing: 10
                Txt { width: parent.width; height: 46; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 14; font { weight: Font.DemiBold; pixelSize: 30 } text: isNaN(units.number(amount.text)) || amount.text === "" ? "…" : Calc.format(Calc.convert(units.number(amount.text), units.from, units.to)) }
                Choice { width: parent.width; value: units.to; options: units.list; onChosen: v => units.to = v }
            }
        }
    }

    Rectangle {
        id: past
        property bool shown: false
        visible: opacity > 0
        opacity: shown ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.ms(120) } }
        z: 50
        anchors { fill: parent; topMargin: 56 }
        color: Theme.dark ? Qt.lighter(Theme.solid, 1.12) : Theme.solid
        ListView {
            id: list
            anchors { fill: parent; margins: 12; bottomMargin: 56 }
            clip: true
            model: root.memory
            boundsBehavior: Flickable.StopAtBounds
            delegate: Tap {
                id: old
                required property var modelData
                width: list.width
                height: 60
                label: modelData.result
                onClicked: { past.shown = false; root.put(modelData.plain) }
                Rectangle { anchors.fill: parent; radius: Theme.radiusM; color: old.hovered ? Theme.cardHover : "transparent" }
                Column {
                    anchors { right: parent.right; left: parent.left; margins: 12; verticalCenter: parent.verticalCenter }
                    Txt { width: parent.width; horizontalAlignment: Text.AlignRight; text: old.modelData.text; dim: true; px: Theme.fontSize - 1 }
                    Txt { width: parent.width; horizontalAlignment: Text.AlignRight; text: old.modelData.result; px: Theme.fontSize + 5; strong: true }
                }
            }
        }
        Txt { anchors.centerIn: parent; visible: root.memory.length === 0; text: qsTr("No results yet"); dim: true }
        Btn { anchors { right: parent.right; bottom: parent.bottom; margins: 12 } visible: root.memory.length > 0; icon: "ui:trash"; text: qsTr("Clear"); onClicked: root.memory = [] }
    }
}
