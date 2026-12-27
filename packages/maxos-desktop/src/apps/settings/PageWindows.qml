import QtQuick
import MaxOS

SetPage {
    title: qsTr("Windows apps")
    note: qsTr("Double-click an .exe or .msi file to install or start it. MaxOS runs it with Wine, without Windows.")
    SetGroup {
        Line { icon: "ui:windows-app"; title: qsTr("Manage Windows apps"); note: qsTr("Installed programs, their settings, and the Windows virtual machine"); link: true; onClicked: Apps.launch("org.maxos.WindowsApps") }
    }
    SetGroup {
        title: qsTr("How they run")
        SetSwitch { pref: "windowsapps.ask"; def: true; icon: "ui:shield"; title: qsTr("Ask before an unknown program runs"); note: qsTr("Programs from the internet can do harm on any system") }
        SetChoice { pref: "windowsapps.graphics"; def: "auto"; icon: "ui:gamepad"; title: qsTr("DirectX graphics"); note: qsTr("Vulkan is much faster and needs a graphics chip from about 2016 or newer"); options: [{ value: "auto", text: qsTr("Automatic") }, { value: "vulkan", text: "Vulkan (DXVK)" }, { value: "opengl", text: "OpenGL (WineD3D)" }] }
        SetSwitch { pref: "windowsapps.offerVm"; def: true; icon: "ui:computer"; title: qsTr("Offer the virtual machine when a program fails"); note: qsTr("It uses your own Windows and license") }
        SetSwitch { pref: "windowsapps.glassTitles"; def: true; icon: "ui:window"; title: qsTr("MaxOS title bars on Windows programs") }
    }
    SetGroup {
        title: qsTr("Files")
        Line { icon: "ui:disk"; title: qsTr("Drive C:"); note: qsTr("The folder Windows programs see as C:"); link: true; onClicked: Apps.run(["maxos-files", "--windows"]) }
    }
}
