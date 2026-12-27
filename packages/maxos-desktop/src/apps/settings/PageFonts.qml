import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Fonts and icons")
    SetGroup {
        title: qsTr("Text")
        SetChoice { look: "fonts.ui"; def: "Inter"; room: 250; icon: "ui:font"; title: qsTr("Font"); options: Look.fonts(false); fontPreview: true }
        SetBar { look: "fonts.size"; def: 13; from: 10; to: 22; icon: "ui:text"; title: qsTr("Text size"); low: "A"; high: "A" }
        SetChoice { look: "fonts.mono"; def: "JetBrains Mono"; room: 250; icon: "ui:code"; title: qsTr("Font for code"); note: qsTr("In the terminal and in text files"); options: Look.fonts(true); fontPreview: true }
        SetBar { look: "fonts.monoSize"; def: 13; from: 9; to: 24; icon: "ui:terminal"; title: qsTr("Terminal text size"); low: "A"; high: "A" }
        Item {
            width: parent.width
            height: sample.implicitHeight + 32
            Column {
                id: sample
                x: 18
                y: 16
                width: parent.width - 36
                spacing: 7
                Txt { width: parent.width; text: qsTr("The quick brown fox jumps over the lazy dog"); px: Theme.fontSize + 6; strong: true }
                Txt { width: parent.width; text: qsTr("This is how text looks in windows, menus and lists. 0123456789") }
                Txt { width: parent.width; text: "if (ready) { start(\"MaxOS\"); } // 0O 1lI"; font.family: Theme.monoFont; px: Theme.monoSize; dim: true }
            }
        }
    }
    SetGroup {
        title: qsTr("Icons")
        SetChoice { look: "icons"; def: "MaxOS"; room: 250; icon: "ui:apps"; title: qsTr("Icon theme"); options: Look.iconThemes() }
        Item {
            width: parent.width
            height: 82
            Row {
                anchors.centerIn: parent
                spacing: 24
                Repeater { model: ["org.maxos.Files", "folder", "folder-documents", "user-trash", "image-x-generic", "text-x-generic", "audio-x-generic", "org.maxos.Settings", "org.maxos.Terminal"]; Icon { required property string modelData; name: modelData; size: 44 } }
            }
        }
    }
    SetGroup {
        title: qsTr("Pointer")
        SetChoice { look: "cursor.name"; def: "MaxOS"; room: 250; icon: "ui:cursor"; title: qsTr("Pointer theme"); options: Look.cursorThemes() }
        SetSegments { look: "cursor.size"; def: 24; icon: "ui:zoom-in"; title: qsTr("Pointer size"); note: qsTr("Programs that are open may need a restart"); options: [{ value: 24, text: qsTr("Normal") }, { value: 32, text: qsTr("Large") }, { value: 48, text: qsTr("Larger") }, { value: 64, text: qsTr("Huge") }] }
        Item {
            width: parent.width
            height: 82
            Row {
                anchors.centerIn: parent
                spacing: 34
                Repeater { model: ["left_ptr", "pointer", "text", "wait", "crosshair", "grab", "ew-resize", "not-allowed"]; Icon { required property string modelData; image: Look.cursorPicture(Theme.cursorTheme, modelData, 48); size: Math.min(48, Theme.cursorSize + 8) } }
            }
        }
    }
}
