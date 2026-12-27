import QtQuick
import MaxOS

// What the lock screen and the sign-in screen have in common: picture, clock, person
// and password. The text is always white on a darkened picture.
Item {
    id: root
    property bool main: true // only one display asks for the password
    property string userName
    property string fullName
    property string picture
    property bool busy: false
    property bool needsPassword: true
    property string message
    property var messages: [] // what arrived, on the lock screen only
    property string button: qsTr("Unlock")
    property bool keys: !KeyMap.keyboard || Prefs.get("accessibility.keyboard", false) // a keyboard on the screen
    signal submit(string password)
    signal powerRequested(string what)
    readonly property color ink: "#ffffff"
    readonly property color faint: "#c8ffffff"
    function clear() { input.clear(); input.forceActiveFocus() }
    function shake() { wobble.restart(); clear() }
    function nextLayout() { ShellLink.setKeyboardLayout((ShellLink.keyboardLayoutIndex + 1) % ShellLink.keyboardLayouts); input.forceActiveFocus() }
    focus: true

    Wallpaper { anchors.fill: parent; source: Theme.wallpaper; mode: Theme.wallpaperMode; color: Theme.solid; blur: 42 }
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0; color: "#66080a12" }
            GradientStop { position: 0.55; color: "#59080a12" }
            GradientStop { position: 1; color: "#99080a12" }
        }
    }
    MouseArea { anchors.fill: parent; onClicked: { menu.shown = false; input.forceActiveFocus() } }

    // Clock
    readonly property date now: clock.now
    Clock { id: clock }
    Column {
        id: time
        visible: !pad.visible || y + height < person.y
        anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: Math.round(root.height * (pad.visible ? 0.05 : 0.11)) }
        Txt { anchors.horizontalCenter: parent.horizontalCenter; text: Qt.formatTime(root.now, Theme.clock24 ? "HH:mm" : "h:mm AP").split(" ")[0]; color: root.ink; px: Math.max(56, Math.round(root.height * 0.115)); font.weight: Font.Medium; font.letterSpacing: -2; font.features: { "tnum": 1 } }
        Txt { anchors.horizontalCenter: parent.horizontalCenter; text: Region.day(root.now); color: root.faint; px: Math.max(17, Math.round(root.height * 0.024)); font.weight: Font.Medium }
    }

    // Messages
    Column {
        id: arrived
        visible: root.main && !pad.visible && root.width >= 900
        anchors { left: parent.left; leftMargin: 36; bottom: parent.bottom; bottomMargin: 36 }
        width: Math.min(360, Math.round(root.width * 0.3))
        spacing: 10
        Txt { visible: root.messages.length > 3; x: 4; text: qsTr("%1 more").arg(root.messages.length - 3); color: root.faint }
        Repeater {
            model: root.messages.slice(0, 3)
            Rectangle {
                id: card
                required property var modelData
                width: arrived.width
                height: texts.implicitHeight + 26
                radius: Theme.radiusM
                color: "#24ffffff"
                border { width: 1; color: "#33ffffff" }
                Icon { id: sign; x: 14; y: 14; name: card.modelData.icon; size: 28 }
                Column {
                    id: texts
                    anchors { left: sign.right; leftMargin: 14; right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter }
                    spacing: 2
                    Txt { width: parent.width; text: card.modelData.app + "  ·  " + Qt.formatTime(new Date(card.modelData.time), Theme.clock24 ? "HH:mm" : "h:mm AP"); color: root.faint; px: Theme.fontSize - 1 }
                    Txt { width: parent.width; text: card.modelData.title; color: root.ink; strong: true }
                    Txt { width: parent.width; visible: text !== ""; text: card.modelData.body; textFormat: Text.StyledText; color: root.ink; wrapMode: Text.Wrap; maximumLineCount: 2 }
                }
            }
        }
    }

    // Person
    Column {
        id: person
        visible: root.main
        anchors.horizontalCenter: parent.horizontalCenter
        y: Math.round(pad.visible ? Math.max(8, pad.y - height - 2) : Math.max(root.height * 0.46, root.height * 0.60 - height / 2))
        width: 320
        spacing: 14
        transform: Translate { id: shift }
        SequentialAnimation {
            id: wobble
            NumberAnimation { target: shift; property: "x"; to: -11; duration: Theme.ms(50) }
            NumberAnimation { target: shift; property: "x"; to: 9; duration: Theme.ms(70) }
            NumberAnimation { target: shift; property: "x"; to: -6; duration: Theme.ms(70) }
            NumberAnimation { target: shift; property: "x"; to: 0; duration: Theme.ms(60) }
        }
        Avatar { anchors.horizontalCenter: parent.horizontalCenter; size: 104; picture: root.picture; name: root.fullName || root.userName }
        Txt { anchors.horizontalCenter: parent.horizontalCenter; text: root.fullName || root.userName; color: root.ink; px: Theme.fontSize + 9; strong: true }
        Rectangle {
            width: parent.width
            height: 46
            radius: 23
            color: input.activeFocus ? "#33ffffff" : "#24ffffff"
            border { width: input.activeFocus ? 2 : 1; color: input.activeFocus ? Theme.accent : "#40ffffff" }
            TextInput {
                id: input
                visible: root.needsPassword
                anchors { left: parent.left; leftMargin: 20; right: eye.visible ? eye.left : go.left; rightMargin: 6; verticalCenter: parent.verticalCenter }
                color: root.ink
                selectionColor: Theme.accent
                font { family: Theme.font; pixelSize: Theme.fontSize + 2 }
                renderType: Text.NativeRendering
                clip: true
                focus: true
                echoMode: eye.pressed ? TextInput.Normal : TextInput.Password
                passwordCharacter: "●"
                inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
                enabled: root.main
                readOnly: root.busy
                onAccepted: root.submit(text)
                Accessible.name: qsTr("Password")
                property bool caps: false
                Keys.onPressed: event => {
                    if (event.key === Qt.Key_Space && (event.modifiers & Qt.MetaModifier)) {
                        event.accepted = true
                        if (ShellLink.keyboardLayouts > 1)
                            root.nextLayout()
                    } else if (event.key === Qt.Key_CapsLock)
                        caps = !caps
                    else if (event.text.length === 1 && event.text.toLowerCase() !== event.text.toUpperCase())
                        caps = (event.text === event.text.toUpperCase()) !== !!(event.modifiers & Qt.ShiftModifier)
                    if (event.key === Qt.Key_Escape)
                        clear()
                }
                Component.onCompleted: forceActiveFocus()
                cursorDelegate: Rectangle { width: 2; color: Theme.accent; visible: input.activeFocus }
                Txt { anchors.fill: parent; visible: input.text === ""; text: qsTr("Password"); color: "#99ffffff"; px: Theme.fontSize + 2 }
            }
            Txt { visible: !root.needsPassword; anchors { left: parent.left; leftMargin: 20; verticalCenter: parent.verticalCenter } text: root.button; color: root.ink; px: Theme.fontSize + 2 }
            Tap {
                id: eye
                visible: input.text !== "" && root.needsPassword && !root.busy
                focusable: false
                anchors { right: go.left; verticalCenter: parent.verticalCenter }
                width: 34
                height: 34
                label: qsTr("Show the password")
                Icon { anchors.centerIn: parent; name: "ui:eye"; size: 18; color: eye.hovered ? root.ink : root.faint }
            }
            Tap {
                id: go
                anchors { right: parent.right; rightMargin: 5; verticalCenter: parent.verticalCenter }
                width: 36
                height: 36
                ringRadius: 18
                enabled: !root.busy
                label: root.button
                onClicked: root.submit(input.text)
                Rectangle { anchors.fill: parent; radius: 18; color: go.pressed ? Qt.darker(Theme.accent, 1.15) : go.hovered ? Qt.lighter(Theme.accent, 1.1) : Theme.accent }
                Busy { anchors.centerIn: parent; visible: root.busy; size: 18; color: Theme.onAccent }
                Icon { anchors.centerIn: parent; visible: !root.busy; name: "ui:arrow-right"; size: 19; color: Theme.onAccent }
            }
        }
        Txt {
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.min(implicitWidth, 420)
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
            text: root.message !== "" ? root.message : input.caps ? qsTr("Caps Lock is on") : " "
            color: root.message !== "" ? "#ffb4b4" : root.faint
        }
    }

    LockKeys {
        id: pad
        visible: root.main && root.keys && root.needsPassword
        width: Math.min(parent.width - 48, 1000)
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 80 }
        layout: Prefs.get("keyboard.layouts", [])?.[number] ?? ""
        number: Math.max(0, ShellLink.keyboardLayoutIndex)
        onTyped: text => { if (!root.busy) input.insert(input.cursorPosition, text); input.forceActiveFocus() }
        onErased: { if (input.cursorPosition > 0) input.remove(input.cursorPosition - 1, input.cursorPosition); input.forceActiveFocus() }
        onEntered: root.submit(input.text)
    }

    // Corner: state of the computer and the power button
    component Round: Tap {
        id: round
        property string icon
        width: 42
        height: 42
        ringRadius: 21
        Rectangle { anchors.fill: parent; radius: 21; color: round.pressed ? "#40ffffff" : round.hovered || round.activeFocus ? "#30ffffff" : "#1affffff" }
        Icon { anchors.centerIn: parent; name: round.icon; size: 20; color: root.ink }
    }
    Row {
        id: corner
        visible: root.main
        anchors { right: parent.right; bottom: parent.bottom; margins: 24 }
        spacing: 10
        layoutDirection: Qt.RightToLeft
        Round { icon: "ui:power"; label: qsTr("Power"); onClicked: menu.shown = !menu.shown }
        Round { visible: root.needsPassword; icon: "ui:keyboard"; label: qsTr("Keyboard on the screen"); onClicked: { root.keys = !root.keys; input.forceActiveFocus() } }
        Tap {
            id: layout
            visible: ShellLink.keyboardLayouts > 1
            width: 52
            height: 42
            ringRadius: 21
            label: qsTr("Keyboard layout")
            onClicked: root.nextLayout()
            Rectangle { anchors.fill: parent; radius: 21; color: layout.hovered ? "#30ffffff" : "#1affffff" }
            Txt { anchors.centerIn: parent; text: Layouts.brief(ShellLink.keyboardLayout); color: root.ink; strong: true }
        }
        Row {
            visible: Power.hasBattery
            height: 42
            spacing: 7
            Icon { anchors.verticalCenter: parent.verticalCenter; name: Power.charging ? "ui:battery-charging" : Power.level < 15 ? "ui:battery-low" : "ui:battery"; size: 21; color: root.ink }
            Txt { anchors.verticalCenter: parent.verticalCenter; text: qsTr("%1 %").arg(Power.level); color: root.ink; rightPadding: 6 }
        }
    }
    Rectangle {
        id: menu
        property bool shown: false
        readonly property bool others: Object.keys(Session.signedIn).some(name => name !== Session.userName) // their work would be lost
        visible: opacity > 0
        opacity: shown ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.ms(120) } }
        anchors { right: parent.right; rightMargin: 24; bottom: parent.bottom; bottomMargin: 76 }
        width: 190
        height: items.height + 12
        radius: Theme.radius
        color: "#e6181b26"
        border { width: 1; color: "#2effffff" }
        Column {
            id: items
            x: 6
            y: 6
            width: parent.width - 12
            Txt {
                visible: menu.others
                width: parent.width
                padding: 10
                text: qsTr("Somebody else is signed in. They have to sign out before the computer can restart or shut down.")
                color: root.ink
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
            }
            Repeater {
                model: [
                    Session.canSuspend ? { id: "sleep", text: qsTr("Sleep"), icon: "ui:sleep" } : null,
                    menu.others ? null : { id: "restart", text: qsTr("Restart"), icon: "ui:restart" },
                    menu.others ? null : { id: "off", text: qsTr("Shut down"), icon: "ui:power" },
                ].filter(e => e)
                Tap {
                    id: entry
                    required property var modelData
                    width: parent.width
                    height: 40
                    label: modelData.text
                    onClicked: {
                        menu.shown = false
                        if (modelData.id === "sleep") Session.suspend()
                        else if (modelData.id === "restart") Session.restart()
                        else Session.shutDown()
                    }
                    Rectangle { anchors.fill: parent; radius: Theme.radiusM; color: entry.hovered || entry.activeFocus ? "#24ffffff" : "transparent" }
                    Icon { id: sign; x: 12; anchors.verticalCenter: parent.verticalCenter; name: entry.modelData.icon; size: 18; color: root.ink }
                    Txt { anchors { left: sign.right; leftMargin: 12; verticalCenter: parent.verticalCenter } text: entry.modelData.text; color: root.ink }
                }
            }
        }
    }
}
