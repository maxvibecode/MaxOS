import QtQuick
import MaxOS

// A panel that is made when it is first needed and thrown away some time after its last use
QtObject {
    id: root
    default property Component panel
    property string name // its name in Ctl.open
    property bool wanted: name !== "" && Ctl.open === name
    property int rest: 30 // seconds without use; 0 keeps it
    property QtObject made: null
    function need() {
        if (!made)
            made = panel.createObject(null)
        if (rest > 0)
            gone.restart()
        return made
    }
    onWantedChanged: if (wanted) need()
    Component.onCompleted: if (wanted) need()
    property Timer gone: Timer {
        interval: root.rest * 1000
        onTriggered: {
            if (root.wanted || root.made.shown) {
                restart()
            } else {
                root.made.destroy()
                root.made = null
            }
        }
    }
}
