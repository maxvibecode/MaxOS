import QtQuick
import MaxOS

Flyout {
    id: root
    name: "start"
    align: Theme.barAlign === "start" ? "start" : "center"
    panelWidth: Theme.startLayout === "list" ? 380 : Theme.startColumns * 96 + 64
    panelHeight: 660
    property string view: "home" // home or all
    readonly property bool searching: field.text.trim() !== ""
    property int picked: 0
    onOpening: {
        view = Theme.startLayout === "list" ? "all" : "home"
        field.text = ""
        picked = 0
        field.take()
        Recents.refresh()
    }

    readonly property var results: searching ? Finder.results : []
    function go(r, elsewhere) {
        if (!r)
            return
        Ctl.close()
        switch (r.kind) {
        case "app": Apps.launch(r.id); break
        case "setting": Ctl.settings(r.id); break
        case "file": elsewhere ? Apps.run(["maxos-files", "--select", r.id]) : Apps.open(r.id); break
        case "math": Clipboard.put(r.id); break
        case "run": Apps.runLine(r.id); break
        case "web": Apps.open(r.id); break
        }
    }

    Field {
        id: field
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 20 }
        implicitHeight: 42
        px: Theme.fontSize + 1
        icon: "ui:search"
        hint: qsTr("Search apps, settings and files")
        clearable: true
        onTextChanged: { root.picked = 0; Finder.query = text }
        onAccepted: root.searching ? root.go(root.results[root.picked]) : undefined
        input.Keys.onPressed: event => {
            if (event.key === Qt.Key_Down || event.key === Qt.Key_Up) {
                if (root.searching)
                    root.picked = Math.max(0, Math.min(root.results.length - 1, root.picked + (event.key === Qt.Key_Down ? 1 : -1)))
                else if (event.key === Qt.Key_Down)
                    (root.view === "home" ? pins : all).forceActiveFocus()
                event.accepted = true
            }
        }
    }

    // --- Pinned apps and recent files
    Item {
        id: home
        visible: !root.searching && root.view === "home"
        anchors { left: parent.left; right: parent.right; top: field.bottom; bottom: foot.top; margins: 20; topMargin: 16; bottomMargin: 0 }
        Txt { id: head; x: 8; height: 30; text: qsTr("Pinned"); strong: true }
        Btn {
            anchors { right: parent.right; verticalCenter: head.verticalCenter }
            kind: "normal"
            text: qsTr("All apps")
            px: Theme.fontSize - 1
            implicitHeight: 28
            onClicked: root.view = "all"
        }
        GridView {
            id: pins
            readonly property int rows: Theme.startRecent ? 3 : 5
            anchors { left: parent.left; right: parent.right; top: head.bottom; topMargin: 6 }
            height: Math.min(Math.ceil(count / Theme.startColumns), rows) * cellHeight
            cellWidth: Math.floor(width / Theme.startColumns)
            cellHeight: 94
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            pixelAligned: true
            keyNavigationEnabled: true
            snapMode: GridView.SnapToRow
            readonly property var ids: (Prefs.revision, Apps.revision, Prefs.get("start.pinned", []).filter(id => Apps.info(id).id))
            model: ids
            delegate: AppTile {
                required property string modelData
                width: pins.cellWidth
                height: pins.cellHeight
                app: Apps.info(modelData)
                pinned: true
            }
            Wheel { view: pins }
            ScrollMark { parent: pins; view: pins }
        }
        Txt { id: recentHead; visible: Theme.startRecent && Recents.files.length > 0; anchors { top: pins.bottom; topMargin: 14 } x: 8; height: 30; text: qsTr("Recent"); strong: true }
        Grid {
            visible: recentHead.visible
            anchors { left: parent.left; right: parent.right; top: recentHead.bottom; topMargin: 4 }
            columns: width > 480 ? 2 : 1
            Repeater {
                model: Recents.files.slice(0, parent.columns * Math.max(0, Math.floor((home.height - parent.y) / 52)))
                Tap {
                    id: recent
                    required property var modelData
                    width: Math.floor(home.width / (home.width > 480 ? 2 : 1))
                    height: 52
                    label: modelData.name
                    tip: modelData.path
                    onClicked: { Ctl.close(); Apps.open(modelData.path) }
                    Rectangle { anchors { fill: parent; margins: 2 } radius: Theme.radiusM; color: recent.pressed ? Theme.cardPressed : recent.hovered ? Theme.cardHover : "transparent" }
                    Icon { id: fileIcon; x: 10; anchors.verticalCenter: parent.verticalCenter; size: 30; name: recent.modelData.icon; fallback: "text-x-generic" }
                    Column {
                        anchors { left: fileIcon.right; leftMargin: 11; right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                        spacing: 1
                        Txt { width: parent.width; text: recent.modelData.name; elide: Text.ElideMiddle }
                        Txt { width: parent.width; text: recent.modelData.when; dim: true; px: Theme.fontSize - 2 }
                    }
                }
            }
        }
    }

    // --- Everything, by letter
    Item {
        visible: !root.searching && root.view === "all"
        anchors { left: parent.left; right: parent.right; top: field.bottom; bottom: foot.top; margins: 20; topMargin: 16; bottomMargin: 0 }
        Txt { id: allHead; x: 8; height: 30; text: qsTr("All apps"); strong: true }
        Btn {
            visible: Theme.startLayout !== "list"
            anchors { right: parent.right; verticalCenter: allHead.verticalCenter }
            text: qsTr("Back")
            icon: "ui:chevron-left"
            px: Theme.fontSize - 1
            implicitHeight: 28
            onClicked: root.view = "home"
        }
        ListView {
            id: all
            anchors { left: parent.left; right: parent.right; top: allHead.bottom; topMargin: 6; bottom: parent.bottom }
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            pixelAligned: true
            keyNavigationEnabled: true
            currentIndex: -1
            model: root.view === "all" && root.openNow ? (Apps.revision, Apps.list().map(a => ({ app: a, letter: a.letter }))) : []
            section.property: "modelData.letter"
            section.delegate: Txt { required property string section; x: 10; height: 30; text: section; dim: true; strong: true; px: Theme.fontSize - 1 }
            delegate: Tap {
                id: row
                required property int index
                required property var modelData
                readonly property var app: modelData.app
                width: all.width
                height: 44
                label: app.name
                buttons: Qt.LeftButton | Qt.RightButton
                onClicked: Apps.launch(app.id)
                onRightClicked: root.appMenu(row, app)
                Rectangle { anchors { fill: parent; margins: 1 } radius: Theme.radiusM; color: row.pressed ? Theme.cardPressed : row.hovered || row.ListView.isCurrentItem && row.activeFocus ? Theme.cardHover : "transparent" }
                Icon { x: 10; anchors.verticalCenter: parent.verticalCenter; size: 28; name: row.app.icon; fallback: "org.maxos.App" }
                Txt { x: 52; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 120; text: row.app.name }
                Txt { visible: row.app.isNew; anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter } text: qsTr("New"); color: Theme.accent; px: Theme.fontSize - 2 }
            }
            Wheel { view: all }
            ScrollMark { parent: all; view: all }
        }
    }

    // --- Search results
    ListView {
        id: found
        visible: root.searching
        anchors { left: parent.left; right: parent.right; top: field.bottom; bottom: foot.top; margins: 20; topMargin: 12; bottomMargin: 0 }
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        pixelAligned: true
        currentIndex: root.picked
        model: root.results
        section.property: "modelData.group"
        section.delegate: Txt { required property string section; x: 10; height: 32; text: section; dim: true; strong: true; px: Theme.fontSize - 1 }
        delegate: Tap {
            id: hit
            required property int index
            required property var modelData
            readonly property bool on: root.picked === index
            readonly property bool first: index === 0
            width: found.width
            height: first ? 66 : 48
            focusable: false
            label: modelData.text
            buttons: Qt.LeftButton | Qt.RightButton
            onClicked: root.go(modelData)
            onRightClicked: if (modelData.kind === "app") root.appMenu(hit, Apps.info(modelData.id))
            Rectangle { anchors { fill: parent; margins: 1 } radius: Theme.radiusM; color: hit.on ? Theme.cardHover : hit.hovered ? Theme.card : "transparent"; border { width: hit.on ? 1 : 0; color: Theme.line } }
            Icon { id: hitIcon; x: 12; anchors.verticalCenter: parent.verticalCenter; size: hit.first ? 42 : 28; name: hit.modelData.icon; fallback: "org.maxos.App"; color: Theme.textDim }
            Column {
                anchors { left: hitIcon.right; leftMargin: 14; right: folder.visible ? folder.left : parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                spacing: 1
                Txt { width: parent.width; text: hit.modelData.text; px: hit.first ? Theme.fontSize + 2 : Theme.fontSize; font.weight: hit.first ? Font.DemiBold : Font.Normal }
                Txt { width: parent.width; visible: text !== ""; text: hit.modelData.note ?? ""; dim: true; px: Theme.fontSize - 2; elide: Text.ElideMiddle }
            }
            Btn { id: folder; visible: hit.modelData.kind === "file" && (hit.hovered || hovered); anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter } kind: "subtle"; icon: "ui:folder"; tip: qsTr("Show in folder"); focusable: false; onClicked: root.go(hit.modelData, true) }
        }
        Wheel { view: found }
        ScrollMark { parent: found; view: found }
    }

    // --- Person and power
    Item {
        id: foot
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: 62
        Rectangle { anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: 20; rightMargin: 20 } height: 1; color: Theme.line }
        Tap {
            id: person
            anchors { left: parent.left; leftMargin: 18; verticalCenter: parent.verticalCenter }
            width: Math.min(personName.implicitWidth + 62, 260)
            height: 42
            label: Session.fullName
            onClicked: Ctl.showMenu([
                { text: qsTr("Account settings"), icon: "ui:user", action: () => Ctl.settings("accounts") },
                { text: qsTr("Lock"), icon: "ui:lock", action: () => Session.lock() },
                ...(People.list.length > 1 && !Session.live ? [{ text: qsTr("Switch user"), icon: "ui:users", action: () => Session.switchPerson() }] : []),
                { text: qsTr("Sign out"), icon: "ui:logout", action: () => Session.logOut() },
            ], root.onDisplay(person, 0, 0), root.display, true)
            Rectangle { anchors.fill: parent; radius: Theme.radiusM; color: person.pressed ? Theme.cardPressed : person.hovered ? Theme.cardHover : "transparent" }
            Avatar { x: 8; anchors.verticalCenter: parent.verticalCenter; size: 30 }
            Txt { id: personName; x: 48; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 56; text: Session.fullName; font.weight: Font.Medium }
        }
        Row {
            anchors { right: parent.right; rightMargin: 18; verticalCenter: parent.verticalCenter }
            spacing: 4
            Btn { kind: "subtle"; icon: "ui:folder"; px: 14; implicitHeight: 40; tip: qsTr("Files"); onClicked: Apps.launch("org.maxos.Files") }
            Btn { kind: "subtle"; icon: "ui:settings"; px: 14; implicitHeight: 40; tip: qsTr("Settings"); onClicked: Ctl.settings() }
            Btn {
                id: off
                kind: "subtle"
                icon: "ui:power"
                px: 14
                implicitHeight: 40
                tip: Updates.ready ? qsTr("Power: an update is ready") : qsTr("Power")
                Rectangle { visible: Updates.ready; width: 8; height: 8; radius: 4; color: Theme.accent; anchors { right: parent.right; top: parent.top; margins: 7 } }
                onClicked: Ctl.showMenu([
                    { text: qsTr("Lock"), icon: "ui:lock", action: () => Session.lock() },
                    { text: qsTr("Sleep"), icon: "ui:sleep", enabled: Session.canSuspend, action: () => Session.suspend() },
                    Session.canHibernate ? { text: qsTr("Hibernate"), icon: "ui:download", action: () => Session.hibernate() } : null,
                    { separator: true },
                    { text: Updates.ready ? qsTr("Update and restart") : qsTr("Restart"), icon: "ui:restart", action: () => Session.restart() },
                    { text: qsTr("Shut down"), icon: "ui:power", action: () => Session.shutDown() },
                ], root.onDisplay(off, 0, 0), root.display, true)
            }
        }
    }

    function appMenu(item, app) {
        const pins = Prefs.get("start.pinned", [])
        const pinned = pins.includes(app.id)
        const bar = Prefs.get("taskbar.pinned", [])
        const entries = (app.actions ?? []).map(a => ({ text: a.name, icon: a.icon || "ui:chevron-right", action: () => Apps.launch(app.id, a.id) }))
        if (entries.length)
            entries.push({ separator: true })
        entries.push(
            { text: pinned ? qsTr("Unpin from Start") : qsTr("Pin to Start"), icon: pinned ? "ui:unpin" : "ui:pin", action: () => Prefs.set("start.pinned", pinned ? pins.filter(i => i !== app.id) : [...pins, app.id]) },
            { text: bar.includes(app.id) ? qsTr("Unpin from taskbar") : qsTr("Pin to taskbar"), icon: "ui:taskbar", action: () => Prefs.set("taskbar.pinned", bar.includes(app.id) ? bar.filter(i => i !== app.id) : [...bar, app.id]) },
            ...(Apps.severalCards() ? [{ text: qsTr("Run on the fast graphics card"), icon: "ui:gpu", action: () => Apps.launch(app.id, "", [], true) }] : []),
            { separator: true },
            { text: qsTr("Uninstall"), icon: "ui:trash", action: () => Apps.run(["maxos-store", "--remove", app.id]) })
        Ctl.showMenu(entries, root.onDisplay(item, item.width / 2, item.height / 2), root.display, false)
    }
}
