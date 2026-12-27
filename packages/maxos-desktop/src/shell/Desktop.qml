import QtQuick
import MaxOS

// The wallpaper of one display. A click on it is a click beside the icons.
Backdrop {
    id: root
    property DesktopIcons icons: null
    source: Theme.wallpaper
    mode: Theme.wallpaperMode
    color: Theme.solid
    keys: icons ? icons.keys : null
    onPressed: (x, y, button) => icons.press(x, y)
    onMoved: (x, y) => { if (display === icons.display) icons.move(x, y) }
    onReleased: (x, y, button) => icons.release(x, y, button, display)
    onDropped: (paths, move) => icons.drop(paths, move)
}
