import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Notifications")
    readonly property var senders: (Prefs.revision, Prefs.get("notifications.senders", []))
    readonly property var muted: (Prefs.revision, Prefs.get("notifications.muted", []))
    SetGroup {
        SetSwitch { pref: "notifications.quiet"; icon: "ui:bell-off"; title: qsTr("Do not disturb"); note: qsTr("Messages go to the notification center without a banner or sound") }
        SetSwitch { pref: "notifications.fullscreen"; def: true; icon: "ui:fullscreen"; title: qsTr("Quiet in full screen"); note: qsTr("No banners over games, films and presentations") }
        SetChoice { pref: "notifications.seconds"; def: 6; icon: "ui:clock"; title: qsTr("Show banners for"); options: [{ value: 4, text: qsTr("4 seconds") }, { value: 6, text: qsTr("6 seconds") }, { value: 10, text: qsTr("10 seconds") }, { value: 20, text: qsTr("20 seconds") }] }
        SetSwitch { pref: "notifications.lockscreen"; icon: "ui:lock"; title: qsTr("Show messages on the lock screen"); note: qsTr("Anyone near the computer can read them") }
    }
    SetGroup {
        title: qsTr("Apps")
        note: root.senders.length ? qsTr("Apps that sent a message so far.") : qsTr("Apps appear here once they sent a message.")
        visible: true
        Repeater {
            model: root.senders
            Line {
                id: app
                required property string modelData
                readonly property var info: (Apps.revision, Apps.info(modelData))
                icon: "ui:bell"
                title: info.name || modelData
                Toggle { anchors.verticalCenter: parent.verticalCenter; label: app.title; on: !root.muted.includes(app.modelData); onToggled: v => Prefs.set("notifications.muted", v ? root.muted.filter(m => m !== app.modelData) : root.muted.concat([app.modelData])) }
            }
        }
    }
}
