import QtQuick
import MaxOS

Line {
    id: root
    property string look
    property string pref
    property var def
    property var options: []
    property var value: Setup.read(look, pref, def)
    property int room: 220
    property alias fontPreview: choice.fontPreview
    signal chosen(var value)
    Choice {
        id: choice
        anchors.verticalCenter: parent.verticalCenter
        width: root.room
        label: root.title
        options: root.options
        value: root.value
        onChosen: v => { Setup.write(root.look, root.pref, v); root.chosen(v) }
    }
}
