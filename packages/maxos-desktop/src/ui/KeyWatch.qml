pragma Singleton
import QtQuick
import MaxOS

// Knows if people use the keyboard, and holds the one visible hint
QtObject {
    id: root
    property bool keyboard: InputWatch.keyboard
    property var tipOwner: null
    property string tipText
    signal tipRequested(Item owner, string text)
    function showTip(owner, text) {
        tipOwner = owner
        tipText = text
        tipRequested(owner, text)
    }
    function hideTip(owner) {
        if (tipOwner === owner)
            tipOwner = null
    }
}
