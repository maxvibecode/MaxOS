pragma Singleton
import QtQuick
import MaxOS

// Which taskbar button shows pictures of its windows
QtObject {
    id: root
    property Item owner: null
    property var windows: []
    property var bar: null
    property bool held: false
    function show(item, list, on) { owner = item; windows = list; bar = on; gone.stop() }
    function leave(item) { if (owner === item) gone.restart() }
    function close() { owner = null; held = false }
    onHeldChanged: held ? gone.stop() : gone.restart()
    property Timer gone: Timer { interval: 220; onTriggered: if (!root.held) root.close() }
}
