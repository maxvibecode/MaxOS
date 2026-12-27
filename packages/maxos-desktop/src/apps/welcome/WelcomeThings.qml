import QtQuick
import MaxOS

WelcomePage {
    id: root
    title: qsTr("Bring your things along")
    note: qsTr("Files, programs and devices from Windows or another Linux keep working.")
    readonly property var windowsDrive: Drives.list.find(d => /ntfs/i.test(d.type) && !d.system) ?? null
    SetGroup {
        Line { icon: "ui:folder"; title: qsTr("Files"); note: root.windowsDrive ? qsTr("“%1” is a Windows drive. Open it and copy what you need, or just use it where it is.").arg(root.windowsDrive.name) : qsTr("Plug in a USB drive or open a network folder. Windows drives work too, even with BitLocker."); Btn { text: qsTr("Open Files"); onClicked: Apps.run(root.windowsDrive ? ["maxos-files", root.windowsDrive.path] : ["maxos-files"]) } }
        Line { icon: "ui:windows-app"; title: qsTr("Windows programs"); note: qsTr("Double-click an .exe or .msi file. It installs and appears in the Start menu, like you are used to."); Btn { text: qsTr("How it works"); onClicked: Apps.launch("org.maxos.WindowsApps") } }
        Line { icon: "ui:store"; title: qsTr("More apps"); note: qsTr("The Store has thousands of free apps: office, chat, games, pictures, music."); Btn { text: qsTr("Open the Store"); onClicked: Apps.launch("org.maxos.Store") } }
        Line { icon: "ui:bluetooth"; title: qsTr("Devices"); note: qsTr("Printers, headphones and controllers set themselves up. Bluetooth devices need to be paired once."); Btn { text: qsTr("Pair a device"); onClicked: Apps.run(["maxos-settings", "bluetooth"]) } }
    }
}
