import QtQuick
import MaxOS

// "Allow this program to use the camera?"
Panel {
    id: root
    property var q: ({}) // stays while the panel fades out
    readonly property var app: Apps.info(q.app ?? "")
    property bool early: true // somebody who is typing must not answer by accident
    readonly property string mark: {
        const names = { camera: "ui:camera", microphone: "ui:mic", screenshot: "ui:screenshot", screenshooter: "ui:screenshot", location: "ui:map-pin", wallpaper: "ui:wallpaper", background: "ui:apps" }
        return names[Object.keys(names).find(n => String(q.icon ?? "").includes(n))] ?? "ui:shield"
    }
    // The portal names only programs in a sandbox, and its own words for the others are clumsy
    readonly property string who: app.name || qsTr("a program")
    readonly property string title: mark === "ui:camera" ? qsTr("Allow %1 to use the camera?").arg(who)
        : mark === "ui:screenshot" ? qsTr("Allow %1 to take pictures of the screen?").arg(who) : q.title ?? ""
    readonly property string words: !app.name && (mark === "ui:camera" || mark === "ui:screenshot")
        ? qsTr("If you don't know which program asks, or why, don't allow it.") : q.text || q.details || ""
    function take() {
        if (Consent.active) {
            q = Consent.question
            early = true
            late.restart()
            body.forceActiveFocus()
        }
    }
    shown: Consent.active
    display: Ctl.screen
    layer: Panel.Overlay
    scope: "maxos-ask"
    reserve: -1
    keyboard: Panel.AllKeys
    appear: Panel.Fade
    edges: Panel.TopEdge | Panel.BottomEdge | Panel.LeftEdge | Panel.RightEdge
    width: display.size.width
    height: display.size.height
    onShownChanged: if (shown) Ctl.close()
    Component.onCompleted: take()
    Connections { target: Consent; function onChanged() { root.take() } }
    Timer { id: late; interval: 500; onTriggered: root.early = false }
    Rectangle { anchors.fill: parent; color: Qt.rgba(0, 0, 0, 0.5) }
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }
    Glass {
        anchors.centerIn: parent
        width: 450
        height: rows.implicitHeight + 52
        radius: Theme.radius + 4
        shadow: Theme.shadow
        strength: Theme.blur
        Sheet { anchors.fill: parent; radius: parent.radius; dense: true }
        FocusScope {
            id: body
            anchors.fill: parent
            focus: true
            Keys.onEscapePressed: Consent.answer(false)
            Column {
                id: rows
                x: 26
                y: 26
                width: parent.width - 52
                spacing: 16
                Row {
                    width: parent.width
                    spacing: 14
                    Icon { id: sign; name: root.mark; size: 34; color: Theme.accent }
                    Txt { width: parent.width - sign.width - 14; anchors.verticalCenter: sign.verticalCenter; text: root.title; px: Theme.fontSize + 5; strong: true; wrapMode: Text.WordWrap; elide: Text.ElideNone }
                }
                Row {
                    width: parent.width
                    spacing: 12
                    visible: face.visible || root.words !== ""
                    Icon { id: face; visible: !!root.app.name; name: root.app.icon ?? ""; fallback: "org.maxos.App"; size: 40 }
                    Column {
                        width: parent.width - (face.visible ? 52 : 0)
                        anchors.verticalCenter: face.visible ? face.verticalCenter : undefined
                        spacing: 2
                        Txt { visible: face.visible; width: parent.width; text: root.app.name ?? ""; strong: true }
                        Txt { visible: text !== ""; width: parent.width; text: root.words; dim: face.visible; wrapMode: Text.WordWrap; elide: Text.ElideNone; lineHeight: 1.2 }
                    }
                }
                Picture { visible: !!root.q.picture; width: parent.width; height: width * 9 / 16; radius: Theme.radius; source: root.q.picture ?? "" }
                Txt {
                    visible: !root.q.picture
                    width: parent.width
                    text: qsTr("MaxOS remembers your answer. You can change it in Settings, under Privacy and security.")
                    dim: true
                    px: Theme.fontSize - 1
                    wrapMode: Text.WordWrap
                    elide: Text.ElideNone
                    lineHeight: 1.2
                }
                Row {
                    anchors.right: parent.right
                    spacing: 10
                    Btn { text: root.q.no || qsTr("Don't allow"); enabled: !root.early; onClicked: Consent.answer(false) }
                    Btn { kind: "primary"; text: root.q.yes || qsTr("Allow"); enabled: !root.early; onClicked: Consent.answer(true) }
                }
            }
        }
    }
}
