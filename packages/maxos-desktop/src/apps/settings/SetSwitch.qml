import QtQuick
import MaxOS

Line {
    id: root
    property string look
    property string pref
    property bool def: false
    property bool invert: false
    property bool on: Setup.read(look, pref, def) !== invert
    signal toggled(bool on)
    Toggle {
        anchors.verticalCenter: parent.verticalCenter
        label: root.title
        on: root.on
        onToggled: v => { Setup.write(root.look, root.pref, v !== root.invert); root.toggled(v) }
    }
}
