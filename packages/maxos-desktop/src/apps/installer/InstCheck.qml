import QtQuick
import MaxOS

// The last look before anything happens. What it says comes from the installer itself.
InstPage {
    id: root
    title: qsTr("Is everything right?")
    note: facts ? "" : qsTr("Checking the drive once more…")
    property var facts: null
    property string problem
    readonly property var lost: facts?.lost ?? []
    readonly property var stops: facts?.stops ?? [] // each Windows whose start files are among that
    function stopped(w) {
        return w.other ? qsTr("%1 on %2 won't start any more. Its start files are on this drive.").arg(w.title).arg(w.disk)
                       : qsTr("%1 won't start any more. Its start files are among this.").arg(w.title)
    }
    ready: facts !== null
    danger: lost.length > 0
    accept: lost.length > 0 ? qsTr("Erase and install") : qsTr("Install")
    function agree() { sure.open() }
    function words(p) { return p.title + " (" + p.text + ")" }
    Job {
        id: check
        command: ["pkexec", "/usr/bin/maxos-install", "explain", "-"]
        onFinished: (code, output) => {
            let answer = {}
            try { answer = JSON.parse(output.trim().split("\n").pop()) } catch (e) { answer = { error: qsTr("The drive could not be checked.") } }
            root.problem = answer.error ?? ""
            root.facts = answer.error ? null : answer
            InstallPlan.explained = root.facts
        }
    }
    Component.onCompleted: check.run(check.command, InstallPlan.wish())

    Item { width: parent.width; height: 160; visible: !root.facts && root.problem === ""; Busy { anchors.centerIn: parent; size: 34 } }
    Card {
        visible: root.problem !== ""
        width: parent.width
        Line { icon: "ui:warning"; title: qsTr("This can't be installed yet"); note: root.problem; Btn { text: qsTr("Choose again"); onClicked: { InstallPlan.loaded = false; InstallPlan.step = 1 } } }
    }
    Card {
        visible: root.facts !== null
        width: parent.width
        pad: 20
        spacing: 12
        Row {
            spacing: 14
            Icon { name: "ui:disk"; size: 28; color: Theme.accent; anchors.verticalCenter: parent.verticalCenter }
            Column {
                spacing: 2
                Txt { text: root.facts?.disk ?? ""; strong: true; px: Theme.fontSize + 1 }
                Txt { dim: true; text: root.facts ? qsTr("MaxOS gets %1").arg(Drives.size(root.facts.space)) + (root.facts.encrypted ? ",  " + qsTr("encrypted") : "") : "" }
            }
        }
        Rectangle { width: parent.width; height: 1; color: Theme.line; opacity: 0.7; visible: root.lost.length > 0 }
        Txt { visible: root.lost.length > 0; text: root.facts?.everything ? qsTr("Everything on this drive will be deleted:") : qsTr("This will be deleted:"); color: Theme.danger; font.weight: Font.DemiBold }
        Repeater {
            model: root.lost
            Row {
                required property var modelData
                spacing: 10
                Icon { name: "ui:trash"; size: 17; color: Theme.danger; anchors.verticalCenter: parent.verticalCenter }
                Txt { text: parent.modelData.title; font.weight: Font.Medium }
                Txt { text: parent.modelData.text; dim: true }
            }
        }
        Repeater {
            model: root.stops
            Row {
                required property var modelData
                spacing: 10
                Icon { name: "ui:warning"; size: 17; color: Theme.danger; anchors.verticalCenter: parent.verticalCenter }
                Txt { text: root.stopped(parent.modelData); font.weight: Font.Medium; color: Theme.danger; wrapMode: Text.Wrap; width: Math.min(implicitWidth, root.width - 70) }
            }
        }
        Txt { visible: root.facts !== null && root.lost.length === 0; text: qsTr("Nothing will be deleted."); color: Theme.good; font.weight: Font.DemiBold }
        Txt { visible: !!root.facts?.shrink; width: parent.width; text: root.facts?.shrink ? qsTr("%1 gets smaller, from %2 to %3. Its files stay.").arg(root.facts.shrink.title).arg(Drives.size(root.facts.shrink.from)).arg(Drives.size(root.facts.shrink.to)) : ""; dim: true }
        Txt { visible: (root.facts?.kept ?? []).length > 0; text: qsTr("This stays: %1").arg((root.facts?.kept ?? []).map(p => p.title).join(", ")); dim: true; width: parent.width; wrapMode: Text.WordWrap; elide: Text.ElideNone }
    }
    Card {
        visible: root.facts !== null
        width: parent.width
        Line { icon: "ui:user"; title: InstallPlan.full || InstallPlan.user; note: qsTr("User name %1 on the computer %2").arg(InstallPlan.user).arg(InstallPlan.computer) + (InstallPlan.autologin ? ", " + qsTr("signs in by itself") : ""); Btn { kind: "subtle"; text: qsTr("Change"); onClicked: InstallPlan.step = 2 } }
        Line { icon: "ui:language"; title: Region.languages().find(l => l.value === InstallPlan.language)?.text ?? InstallPlan.language; note: qsTr("Keyboard: %1, time zone: %2").arg(Region.keyboardName(InstallPlan.keyboard)).arg(InstallPlan.timezone.split("/").pop().replace(/_/g, " ")); Btn { kind: "subtle"; text: qsTr("Change"); onClicked: InstallPlan.step = 0 } }
    }
    Ask {
        id: sure
        cardWidth: 540
        icon: root.lost.length ? "ui:warning" : "ui:download"
        danger: root.lost.length > 0
        title: root.facts?.everything && root.lost.length ? qsTr("Erase %1?").arg(InstallPlan.disk?.name ?? "") : root.lost.length ? qsTr("Delete this for good?") : qsTr("Install MaxOS now?")
        text: qsTr("Drive: %1").arg(root.facts?.disk ?? "") + "\n\n" + (root.lost.length
            ? root.lost.map(p => "•  " + root.words(p)).join("\n") + "\n\n" + (stops.length ? stops.map(stopped).join("\n") + "\n\n" : "") + qsTr("These files can't be brought back afterwards.")
            : qsTr("Nothing on it will be deleted."))
        accept: root.accept
        cancel: qsTr("Go back")
        onAccepted: InstallPlan.step = 4
    }
}
