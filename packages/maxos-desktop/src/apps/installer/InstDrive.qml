import QtQuick
import MaxOS

InstPage {
    id: root
    title: qsTr("Where should MaxOS go?")
    note: InstallPlan.disks.length > 1 ? qsTr("Choose a drive and how to use it.") : ""
    readonly property var disk: InstallPlan.disk
    readonly property var beside: disk?.beside ?? null
    readonly property bool phraseFine: !InstallPlan.encrypt || (InstallPlan.passphrase.length >= 8 && InstallPlan.passphrase === again.text)
    ready: InstallPlan.loaded && InstallPlan.driveReady && phraseFine
    hint: InstallPlan.loaded && disk && InstallPlan.mode === "" ? qsTr("Choose how to use this drive.") : InstallPlan.loaded && disk && InstallPlan.mode === "manual" && !InstallPlan.driveReady ? qsTr("Choose what MaxOS goes on: a partition or free space.") : !InstallPlan.encrypt ? "" : InstallPlan.passphrase.length < 8 ? qsTr("The disk password needs 8 characters or more.") : InstallPlan.passphrase !== again.text ? qsTr("Type the same disk password twice.") : ""
    function about(d) {
        if (d.problem === "live")
            return qsTr("MaxOS is running from this drive")
        if (d.problem === "small")
            return qsTr("Too small, MaxOS needs 20 GB")
        if (d.problem === "readonly")
            return qsTr("Write-protected")
        const systems = d.partitions.filter(p => p.system !== "").map(p => p.system)
        if (systems.length)
            return systems.filter((s, i) => systems.indexOf(s) === i).join(", ")
        if (d.partitions.some(p => p.fs === "BitLocker"))
            return qsTr("Windows, locked with BitLocker")
        const data = d.partitions.filter(p => !["efi", "reserved", "bios", "recovery"].includes(p.role))
        return data.length === 0 ? qsTr("Empty") : data.map(p => p.title).slice(0, 3).join(", ")
    }
    function why(problem) {
        return ({
            asleep: qsTr("%1 is asleep, not shut down, so its drive can't be changed safely. Start Windows, hold Shift while you click Shut down, then start this drive again."),
            check: qsTr("The drive of %1 needs a check first. Start Windows, open the Command Prompt as administrator, run “chkdsk C: /f”, restart Windows twice and try again."),
            bitlocker: qsTr("%1 is locked with BitLocker, and only Windows can make a locked drive smaller. In Windows, open Disk Management, right-click C:, choose Shrink Volume and free at least 30 GB. Then start this drive again."),
            firmware: qsTr("%1 starts in another way than this USB drive did. In the firmware's boot menu, choose the entry of the USB drive ") + (InstallPlan.firmware === "uefi" ? qsTr("without “UEFI” in its name.") : qsTr("that starts with “UEFI”.")),
            four: qsTr("This drive already has four main partitions, the most its old partition table allows. Remove one in Windows or set the drive up by hand."),
            nospace: qsTr("There is not enough free space beside %1. MaxOS needs at least 25 GB."),
            full: qsTr("There is not enough free space beside %1. MaxOS needs at least 25 GB."),
        }[problem] ?? qsTr("This is not possible here.")).replace("%1", beside?.system ?? "Windows")
    }

    Item { width: parent.width; height: 200; visible: !InstallPlan.loaded; Column { anchors.centerIn: parent; spacing: 16; Busy { anchors.horizontalCenter: parent.horizontalCenter; size: 34 } Txt { text: qsTr("Looking at the drives of this computer…"); dim: true } } }
    Txt { visible: InstallPlan.loaded && InstallPlan.error !== ""; width: parent.width; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: InstallPlan.error; color: Theme.warn }
    Txt { visible: InstallPlan.loaded && InstallPlan.error === "" && InstallPlan.disks.filter(d => d.problem === "").length === 0; width: parent.width; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: qsTr("No drive was found that MaxOS can go on. If this computer has one, its firmware may hide it: look for a setting called “SATA mode”, “RAID” or “Intel RST” and change it to “AHCI”."); color: Theme.warn }

    // Drives
    Grid {
        width: parent.width
        visible: InstallPlan.loaded
        columns: InstallPlan.disks.length > 1 && width > 620 ? 2 : 1
        spacing: 12
        Repeater {
            model: InstallPlan.disks
            Tap {
                id: card
                required property var modelData
                readonly property bool on: InstallPlan.diskPath === modelData.path
                width: (parent.width - (parent.columns - 1) * 12) / parent.columns
                height: 98
                enabled: modelData.problem === ""
                opacity: enabled ? 1 : 0.55
                label: modelData.name
                ringRadius: Theme.radius
                onClicked: if (!on) InstallPlan.take(modelData.path)
                Rectangle { anchors.fill: parent; radius: Theme.radius; color: card.hovered ? Theme.cardHover : Theme.card; border { width: card.on && InstallPlan.disks.length > 1 ? 2 : 1; color: card.on && InstallPlan.disks.length > 1 ? Theme.accent : Theme.line } }
                Icon { id: mark; x: 18; y: 17; name: card.modelData.usb ? "ui:drive-usb" : "ui:disk"; size: 28; color: card.on ? Theme.accent : Theme.textDim }
                Column {
                    anchors { left: mark.right; leftMargin: 16; right: parent.right; rightMargin: 18 }
                    y: 14
                    spacing: 2
                    Txt { width: parent.width; text: card.modelData.name; strong: true }
                    Txt { width: parent.width; text: card.modelData.sizeText + "  ·  " + root.about(card.modelData); dim: true; px: Theme.fontSize - 1 }
                }
                DiskBar { x: 18; width: parent.width - 36; anchors { bottom: parent.bottom; bottomMargin: 15 } disk: card.modelData }
            }
        }
    }

    Item { width: 1; height: 2 }

    // How
    PickCard {
        visible: root.beside !== null
        on: InstallPlan.mode === "alongside"
        usable: !!root.beside?.how
        icon: "ui:layout"
        title: qsTr("Install beside %1").arg(root.beside?.system ?? "")
        tag: usable ? qsTr("Keeps everything") : ""
        note: usable ? qsTr("Both systems stay. A menu asks which one to start.") : root.why(root.beside?.problem ?? "")
        onChosen: InstallPlan.mode = "alongside"
        Item {
            width: parent.width
            height: 88
            readonly property real whole: root.beside?.how === "shrink" ? root.beside.whole : root.beside?.region?.[1] ?? 1
            Row {
                width: parent.width
                Txt { width: parent.width / 2; text: root.beside?.how === "shrink" ? qsTr("%1: %2").arg(root.beside.system).arg(Drives.size(parent.parent.whole - share.live * InstallPlan.gib)) : qsTr("Stays free: %1").arg(Drives.size(parent.parent.whole - share.live * InstallPlan.gib)); dim: true }
                Txt { width: parent.width / 2; horizontalAlignment: Text.AlignRight; text: qsTr("MaxOS: %1").arg(Drives.size(share.live * InstallPlan.gib)); font.weight: Font.DemiBold }
            }
            Bar {
                id: share
                y: 26
                width: parent.width
                label: qsTr("Space for MaxOS")
                from: Math.min(to, 25)
                to: Math.max(1, Math.floor((root.beside?.most ?? 0) / InstallPlan.gib))
                step: 1
                value: Math.round(InstallPlan.size / InstallPlan.gib)
                onMoved: v => InstallPlan.size = v * InstallPlan.gib
            }
            Txt { y: 60; width: parent.width; dim: true; px: Theme.fontSize - 1; text: root.beside?.how === "shrink" ? qsTr("Files of %1 are moved closer together to make room. Back up what matters before you go on.").arg(root.beside.system) : qsTr("MaxOS uses space that is free already. Nothing is moved.") }
        }
    }
    PickCard {
        visible: root.disk !== null
        on: InstallPlan.mode === "erase"
        icon: "ui:disk"
        title: root.disk?.partitions.length ? qsTr("Erase the drive and use all of it") : qsTr("Use the whole drive")
        note: root.disk?.partitions.length ? qsTr("Everything on %1 is deleted. The last step lists it once more.").arg(root.disk.name) : qsTr("%1 is empty, so nothing is lost.").arg(root.disk?.name ?? "")
        onChosen: InstallPlan.mode = "erase"
    }
    PickCard {
        id: byHand
        visible: root.disk !== null
        on: InstallPlan.mode === "manual"
        icon: "ui:sliders"
        title: qsTr("Set up the drive by hand")
        note: qsTr("Choose partitions yourself, for example to keep one with your files.")
        onChosen: {
            InstallPlan.mode = "manual"
            Qt.callLater(root.reveal, byHand)
        }
        InstManual { width: parent.width }
    }

    // Encryption
    Card {
        width: parent.width
        visible: root.disk !== null
        Line {
            icon: "ui:lock"
            title: qsTr("Encrypt MaxOS")
            note: qsTr("Nobody can read the files without the disk password, not even with the drive in another computer. You type it at every start.")
            Toggle { anchors.verticalCenter: parent.verticalCenter; label: qsTr("Encrypt MaxOS"); on: InstallPlan.encrypt; onToggled: v => { InstallPlan.encrypt = v; if (v) phrase.take() } }
        }
        Column {
            x: 55
            width: parent.width - 73
            visible: InstallPlan.encrypt
            spacing: 10
            Row {
                spacing: 10
                Field { id: phrase; width: 250; secret: true; hint: qsTr("Disk password"); text: InstallPlan.passphrase; onEdited: t => InstallPlan.passphrase = t; onAccepted: again.take() }
                Field { id: again; width: 250; secret: true; hint: qsTr("Disk password again"); text: InstallPlan.passphrase; bad: text !== "" && text !== InstallPlan.passphrase }
            }
            Row {
                spacing: 9
                Icon { name: "ui:warning"; size: 17; color: Theme.warn }
                Txt { text: qsTr("Write it down. Without it nobody can bring your files back, us included."); dim: true; px: Theme.fontSize - 1 }
            }
            Item { width: 1; height: 8 }
        }
    }
    Btn { visible: InstallPlan.loaded; kind: "subtle"; icon: "ui:refresh"; text: qsTr("Look for drives again"); onClicked: InstallPlan.loaded = false }
}
