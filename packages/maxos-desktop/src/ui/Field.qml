import QtQuick
import MaxOS

// A line of text to type into
Rectangle {
    id: root
    property alias text: input.text
    property alias input: input
    property string hint
    property string icon
    property bool secret: false
    property bool reveal: false
    property bool clearable: false
    property bool bad: false
    property int px: Theme.fontSize
    signal accepted()
    signal edited(string text)
    implicitHeight: Math.max(34, px + 21)
    implicitWidth: 220
    radius: Theme.radiusM
    color: Theme.field
    border.width: input.activeFocus || bad ? 2 : 1
    border.color: bad ? Theme.danger : input.activeFocus ? Theme.accent : Theme.line
    function take() { input.forceActiveFocus(); input.selectAll() }
    Icon {
        id: lead
        visible: root.icon !== ""
        anchors { left: parent.left; leftMargin: 11; verticalCenter: parent.verticalCenter }
        name: root.icon
        size: root.px + 5
        color: Theme.textDim
    }
    TextInput {
        id: input
        anchors {
            left: parent.left
            leftMargin: lead.visible ? lead.width + 20 : 11
            right: tail.left
            rightMargin: 6
            verticalCenter: parent.verticalCenter
        }
        color: Theme.text
        selectionColor: Theme.accent
        selectedTextColor: Theme.onAccent
        font.family: Theme.font
        font.pixelSize: root.px
        renderType: Text.NativeRendering
        clip: true
        selectByMouse: true
        activeFocusOnTab: true
        echoMode: root.secret && !root.reveal ? TextInput.Password : TextInput.Normal
        passwordCharacter: "●"
        inputMethodHints: root.secret ? Qt.ImhSensitiveData | Qt.ImhNoPredictiveText : Qt.ImhNone
        onAccepted: root.accepted()
        onTextEdited: root.edited(text)
        Accessible.role: Accessible.EditableText
        Accessible.name: root.hint
        cursorDelegate: Rectangle {
            width: 2
            color: Theme.accent
            visible: input.activeFocus
            SequentialAnimation on opacity {
                running: input.activeFocus
                loops: Animation.Infinite
                PropertyAction { value: 1 }
                PauseAnimation { duration: 550 }
                PropertyAction { value: 0 }
                PauseAnimation { duration: 450 }
            }
        }
        Txt {
            anchors.fill: parent
            verticalAlignment: Text.AlignVCenter
            visible: input.text === "" && input.preeditText === ""
            text: root.hint
            px: root.px
            color: Theme.textFaint
        }
    }
    MouseArea {
        anchors.fill: parent
        z: -1
        cursorShape: Qt.IBeamCursor
        onPressed: input.forceActiveFocus()
    }
    Row {
        id: tail
        anchors { right: parent.right; rightMargin: 4; verticalCenter: parent.verticalCenter }
        Btn {
            visible: root.secret && input.text !== ""
            kind: "subtle"
            icon: root.reveal ? "ui:eye-off" : "ui:eye"
            implicitHeight: 26
            focusable: false
            onClicked: root.reveal = !root.reveal
        }
        Btn {
            visible: root.clearable && input.text !== ""
            kind: "subtle"
            icon: "ui:close"
            implicitHeight: 26
            focusable: false
            onClicked: { input.clear(); root.edited(""); input.forceActiveFocus() }
        }
    }
}
