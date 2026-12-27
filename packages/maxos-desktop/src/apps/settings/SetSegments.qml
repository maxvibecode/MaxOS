import QtQuick
import MaxOS

Line {
    id: root
    property string look
    property string pref
    property var def
    property var options: []
    property var value: Setup.read(look, pref, def)
    signal chosen(var value)
    Segments {
        anchors.verticalCenter: parent.verticalCenter
        options: root.options
        value: root.value
        onChosen: v => { Setup.write(root.look, root.pref, v); root.chosen(v) }
    }
}
