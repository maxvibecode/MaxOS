import QtQuick
import MaxOS

// The partitions of the chosen drive, and what becomes of each
Column {
    id: root
    spacing: 8
    readonly property var disk: InstallPlan.disk
    readonly property var rows: {
        const out = (disk?.partitions ?? []).map(p => ({ start: p.start, size: p.size, part: p }))
        for (const f of disk?.free ?? [])
            out.push({ start: f.start, size: f.size, part: null })
        return out.sort((a, b) => a.start - b.start)
    }
    function state(row) {
        if (!row.part)
            return InstallPlan.region && InstallPlan.region[0] === row.start ? "system" : "free"
        const p = row.part.path
        return InstallPlan.replace === p ? "system" : InstallPlan.home === p ? (InstallPlan.homeFormat ? "homeNew" : "home") : InstallPlan.efi === p ? "efi" : InstallPlan.deleted.includes(p) ? "delete" : "keep"
    }
    readonly property var words: ({ system: qsTr("MaxOS goes here"), free: qsTr("Free"), home: qsTr("Personal files, kept"), homeNew: qsTr("Personal files, erased first"), efi: qsTr("Start files"), "delete": qsTr("Deleted"), keep: qsTr("Stays as it is") })
    function set(row, what) {
        const p = row.part?.path ?? ""
        if (p !== "") {
            InstallPlan.deleted = InstallPlan.deleted.filter(d => d !== p)
            if (InstallPlan.replace === p) InstallPlan.replace = ""
            if (InstallPlan.home === p) InstallPlan.home = ""
            if (InstallPlan.efi === p) InstallPlan.efi = ""
        }
        if (what === "system") {
            InstallPlan.replace = p
            InstallPlan.region = p === "" ? [row.start, row.size] : null
        } else if (what === "home" || what === "homeNew") {
            InstallPlan.home = p
            InstallPlan.homeFormat = what === "homeNew"
        } else if (what === "efi") {
            InstallPlan.efi = p
        } else if (what === "delete") {
            InstallPlan.deleted = InstallPlan.deleted.concat([p])
        } else if (what === "free") {
            InstallPlan.region = null
        }
    }
    function choices(row) {
        const big = row.size > 17e9, p = row.part
        const out = p ? [{ value: "keep", text: words.keep }] : [{ value: "free", text: words.free }]
        if (big)
            out.push({ value: "system", text: words.system })
        if (p && p.role === "") {
            if (["ext4", "btrfs", "xfs"].includes(p.fs))
                out.push({ value: "home", text: words.home })
            if (p.size > 2e9)
                out.push({ value: "homeNew", text: words.homeNew })
        }
        if (p && p.role === "efi" && InstallPlan.firmware === "uefi")
            out.push({ value: "efi", text: words.efi })
        if (p)
            out.push({ value: "delete", text: words["delete"] })
        return out
    }
    Repeater {
        model: root.rows
        Rectangle {
            id: item
            required property var modelData
            readonly property string now: root.state(modelData)
            width: root.width
            height: 54
            radius: Theme.radiusM
            color: Theme.field
            border { width: now === "system" ? 2 : 1; color: now === "system" ? Theme.accent : now === "delete" || now === "homeNew" ? Theme.danger : Theme.line }
            Column {
                anchors { left: parent.left; leftMargin: 14; right: pick.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                spacing: 1
                Txt { width: parent.width; text: item.modelData.part ? item.modelData.part.title : qsTr("Free space"); font.weight: Font.Medium; dim: !item.modelData.part }
                Txt { width: parent.width; dim: true; px: Theme.fontSize - 2; text: [Drives.size(item.modelData.size), item.modelData.part?.fs, item.modelData.part?.used ? qsTr("%1 used").arg(Drives.size(item.modelData.part.used)) : "", item.modelData.part?.path].filter(t => t).join("  ·  ") }
            }
            Choice { id: pick; anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter } width: 230; options: root.choices(item.modelData); value: item.now; onChosen: v => root.set(item.modelData, v) }
        }
    }
    Txt { width: parent.width; dim: true; px: Theme.fontSize - 1; wrapMode: Text.WordWrap; elide: Text.ElideNone; text: root.rows.length === 0 ? qsTr("This drive has no partitions. Use the whole drive, or make partitions with Disks first.") : qsTr("MaxOS splits its place into a small start partition and the system. Deleted partitions leave free space.") }
    Row {
        spacing: 10
        Btn { icon: "ui:wrench"; text: qsTr("Open Disks"); onClicked: Apps.launch("org.maxos.Disks") }
        Segments { options: [{ value: "btrfs", text: "Btrfs" }, { value: "ext4", text: "ext4" }]; value: InstallPlan.filesystem; onChosen: v => InstallPlan.filesystem = v }
        Txt { anchors.verticalCenter: parent.verticalCenter; dim: true; px: Theme.fontSize - 1; text: InstallPlan.filesystem === "btrfs" ? qsTr("Can go back to restore points") : qsTr("No restore points") }
    }
}
