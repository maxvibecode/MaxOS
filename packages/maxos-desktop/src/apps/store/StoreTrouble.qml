import QtQuick
import MaxOS

// Instead of apps, when there is nothing to show
Item {
    id: root
    property string icon: "ui:wifi-off"
    property string title: qsTr("The store can't be reached")
    property string text
    property bool retry: true
    signal again()
    property int tries
    property bool wasOnline: true
    // When the connection is back it goes on by itself. Names can't be looked up at once then, so it tries more than once.
    Loader {
        active: root.visible && root.retry
        sourceComponent: Timer {
            readonly property bool online: Network.online
            interval: [1500, 5000, 20000, 60000][Math.min(root.tries, 3)]
            running: online
            onRunningChanged: { if (running && !root.wasOnline) root.tries = 0; root.wasOnline = running }
            Component.onCompleted: if (!running) root.wasOnline = false
            onTriggered: { root.tries++; root.again() }
        }
    }
    Column {
        anchors.centerIn: parent
        width: Math.min(440, parent.width - 40)
        spacing: 10
        Icon { anchors.horizontalCenter: parent.horizontalCenter; name: root.icon; size: 46; color: Theme.textFaint }
        Item { width: 1; height: 2 }
        Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: root.title; px: Theme.fontSize + 5; strong: true; wrapMode: Text.WordWrap }
        Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: root.text; dim: true; wrapMode: Text.WordWrap; elide: Text.ElideNone }
        Item { width: 1; height: 4 }
        Btn { visible: root.retry; anchors.horizontalCenter: parent.horizontalCenter; text: qsTr("Try again"); icon: "ui:refresh"; onClicked: root.again() }
    }
}
