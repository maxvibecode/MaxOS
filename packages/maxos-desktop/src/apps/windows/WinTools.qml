import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Tools")
    SetGroup {
        title: qsTr("Inside the Windows layer")
        Line { icon: "ui:disk"; title: qsTr("Drive C:"); note: qsTr("The folder that Windows programs see as C:"); link: true; onClicked: Apps.run(["maxos-files", "--windows"]) }
        Line { icon: "ui:sliders"; title: qsTr("Control Panel"); note: qsTr("Mostly for programs that put a page of their own there"); link: true; onClicked: Apps.run(["maxos-wine", "control"]) }
        Line { icon: "ui:edit"; title: qsTr("Registry"); note: qsTr("Regedit, as in Windows"); link: true; onClicked: Apps.run(["maxos-wine", "regedit"]) }
        Line { icon: "ui:settings"; title: qsTr("Wine settings"); note: qsTr("Libraries, drives and sound of the layer itself, for people who know Wine"); link: true; onClicked: Apps.run(["maxos-wine", "winecfg"]) }
        Line { icon: "ui:windows-app"; title: qsTr("Settings for all Windows programs"); note: qsTr("Graphics, safety questions and more"); link: true; onClicked: Apps.run(["maxos-settings", "windows"]) }
    }
    SetGroup {
        title: qsTr("When something is stuck")
        Line {
            icon: "ui:stop"
            title: qsTr("End all Windows programs")
            note: qsTr("What isn't saved in them is lost")
            Btn { text: qsTr("End"); busy: end.running; onClicked: end.run(["maxos-wine", "stop"]) }
        }
        Line {
            icon: "ui:restore"
            title: qsTr("Start over")
            note: again.said !== "" ? again.said : qsTr("A new, empty drive C: without programs. The old one is kept beside it.")
            Btn { text: qsTr("Start over"); busy: again.running; onClicked: sure.open() }
        }
    }
    Job { id: end }
    Job { id: again; property string said; onFinished: (code, output, error) => said = code === 0 ? qsTr("Done. Drive C: is new.") : error || output }
    Ask {
        id: sure
        icon: "ui:restore"
        danger: true
        title: qsTr("Start over with Windows programs?")
        text: qsTr("All installed Windows programs disappear from the Start menu. Your documents stay, and the old drive C: is kept in your home folder until you delete it.")
        accept: qsTr("Start over")
        onAccepted: again.run(["maxos-wine", "reset"])
    }
}
