import QtQuick
import MaxOS

// The context menu of the shell
Item {
    id: root
    MenuSheet {
        entries: Ctl.menu ?? []
        shown: Ctl.menu !== null && Ctl.menu.length > 0
        display: Ctl.screen
        at: Ctl.menuAt
        up: Ctl.menuUp
    }
}
