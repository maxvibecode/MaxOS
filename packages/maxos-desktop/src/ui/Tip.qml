import QtQuick
import MaxOS

// A hint next to its parent while the pointer rests there
Item {
    id: root
    property string text
    property bool shown: false
    property bool above: false
    anchors.fill: parent
    onShownChanged: shown ? timer.restart() : (timer.stop(), KeyWatch.hideTip(root))
    Component.onDestruction: KeyWatch.hideTip(root)
    Timer {
        id: timer
        interval: 550
        onTriggered: KeyWatch.showTip(root, root.text)
    }
}
