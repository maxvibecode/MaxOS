import QtQuick
import MaxOS

// Other computers in a window: Windows, or anything else that speaks RDP
AppFrame {
    id: root
    title: qsTr("Remote Desktop")
    width: 760
    height: 620
    minimumWidth: 480
    readonly property var computers: (Prefs.revision, Prefs.get("remote.computers") ?? [])
    property string fresh // the address that was used for the first time just now
    property int links: 0 // connections that are open or being opened
    property string trouble

    function opened(args) {
        root.show()
        root.requestActivate()
        const what = args[0] ?? ""
        if (what.endsWith(".rdp"))
            connect({ file: what, name: what.split("/").pop().replace(/\.rdp$/, ""), address: "" }, "")
        else if (what !== "") // mstsc /v:computer
            begin({ address: what.replace(/^\/v:/, ""), name: "", user: "", screen: "window", files: true })
    }
    Component.onCompleted: { address.take(); opened(startArguments) }
    onClosing: close => { if (links > 0) { close.accepted = false; root.hide() } }

    function keep(computer) {
        const others = computers.filter(c => c.address !== computer.address)
        Prefs.set("remote.computers", [Object.assign({}, computer, { used: Date.now() }), ...others])
    }
    function forget(computer) {
        Secrets.forget("rdp:" + computer.address)
        Prefs.set("remote.computers", computers.filter(c => c.address !== computer.address))
    }
    // With a password in the keyring it goes on at once, else a question comes first
    function begin(computer) {
        const known = Object.assign({}, computer, computers.find(c => c.address === computer.address) ?? {})
        const secret = known.user ? Secrets.get("rdp:" + known.address) : ""
        trouble = ""
        if (secret !== "")
            connect(known, secret)
        else
            who.ask(known, "")
    }
    function connect(computer, secret, old) {
        const words = computer.file ? [computer.file] : [
            "/v:" + computer.address, "/u:" + computer.user, "/p:" + secret,
            "/t:" + (computer.name || computer.address), "+clipboard", "/sound:sys:pulse", "/network:auto", "/gfx",
            ...({ full: ["/f", "/floatbar:sticky:off,default:visible,show:fullscreen"], all: ["/multimon"], window: ["/size:80%", "+dynamic-resolution"] })[computer.screen ?? "window"],
            ...(computer.files !== false ? ["+home-drive"] : [])]
        // The first certificate a computer shows is remembered. If it is another one later, somebody has to decide.
        words.push("/cert:tofu", "/wm-class:org.maxos.RemoteDesktop", "/log-level:INFO")
        const job = link.createObject(root, { computer: computer, secret: secret })
        links++
        const program = computer.file ? ["xfreerdp3", ...words] : ["xfreerdp3", "/args-from:stdin"]
        job.run(old ? ["sh", "-c", 'rm -f -- "$0"; exec "$@"', old, ...program] : program, computer.file ? "" : words.join("\n") + "\n")
        quiet.restart()
    }
    function ended(job, code, log) {
        links--
        const c = job.computer
        const wrong = [132, 134, 154, 155, 159].includes(code)
        if (!job.another && (code < 128 || code === 145)) {
            if (!root.visible && links === 0)
                Qt.quit()
        } else {
            root.show()
            root.requestActivate()
            if (job.another) {
                other.computer = c
                other.secret = job.secret
                other.old = (log.match(/host key in (\/.*\/freerdp\/server\/[^\/\n]+\.pem) to get rid/) ?? [])[1] ?? ""
                other.open()
            } else if (wrong && !c.file) {
                Secrets.forget("rdp:" + c.address)
                who.ask(c, qsTr("The name or the password is not right."))
            } else {
                if ([139, 140].includes(code) && c.address === fresh) // mistyped
                    forget(c)
                trouble = /framebuffer format/i.test(log) ? qsTr("The connection to %1 broke off.").arg(c.name || c.address) // its screen was there already
                    : [139, 140].includes(code) ? qsTr("There is no computer with the name %1 in the network.").arg(c.address)
                    : code === 135 ? qsTr("This account is locked for a while, after too many wrong passwords.")
                    : [148, 149, 152].includes(code) ? qsTr("The password of this account has expired. It has to be changed at the computer itself.")
                    : [151, 156, 157, 158, 144].includes(code) ? qsTr("This account may not use Remote Desktop on %1.").arg(c.address)
                    : [131, 141, 147, 137].includes(code) ? qsTr("%1 does not answer. Is it switched on, and is Remote Desktop allowed in its settings? Home editions of Windows can't be controlled this way.").arg(c.name || c.address)
                    : qsTr("The connection to %1 failed (%2).").arg(c.name || c.address).arg(code)
            }
        }
        job.destroy()
    }
    Component {
        id: link
        Job {
            property var computer
            property string secret
            property bool another // it is not the certificate from last time
            // The program would ask about that in a terminal, and wait there for ever
            onLine: text => { if (/ has changed!!!/.test(text)) { another = true; stop() } }
            onFinished: (code, output, error) => root.ended(this, code, output + error)
        }
    }
    // The connection has a window of its own. This one goes away when that has worked.
    Timer { id: quiet; interval: 4000; onTriggered: if (root.links > 0 && !who.shown && !other.shown) root.hide() }

    Scroll {
        anchors.fill: parent
        Item {
            width: parent.width
            height: page.y + page.implicitHeight + 28
            Column {
                id: page
                x: root.width > 640 ? 36 : 18
                y: 24
                width: parent.width - x * 2
                spacing: 20
                Txt { text: qsTr("Use another computer from here"); px: Theme.fontSize + 12; strong: true }
                Row {
                    width: parent.width
                    spacing: 10
                    Field { id: address; width: parent.width - go.width - 10; icon: "ui:computer"; hint: qsTr("Name or address of the computer"); clearable: true; onAccepted: go.clicked() }
                    Btn { id: go; kind: "primary"; text: qsTr("Connect"); busy: root.links > 0 && root.visible; enabled: address.text.trim() !== ""; height: address.height; onClicked: root.begin({ address: address.text.trim(), name: "", user: "", screen: "window", files: true }) }
                }
                Card {
                    visible: root.trouble !== ""
                    width: parent.width
                    pad: 15
                    Row {
                        width: parent.width
                        spacing: 12
                        Icon { name: "ui:error"; size: 20; color: Theme.danger; anchors.verticalCenter: parent.verticalCenter }
                        Txt { width: parent.width - 32; text: root.trouble; wrapMode: Text.WordWrap; elide: Text.ElideNone }
                    }
                }
                SetGroup {
                    visible: root.computers.length > 0
                    title: qsTr("Your computers")
                    Repeater {
                        model: root.computers
                        Line {
                            id: row
                            required property var modelData
                            icon: "ui:monitor"
                            title: modelData.name || modelData.address
                            note: [modelData.name ? modelData.address : "", modelData.user, modelData.used ? Finder.ago(new Date(modelData.used)) : ""].filter(t => t).join(" · ")
                            Btn { text: qsTr("Connect"); onClicked: root.begin(row.modelData) }
                            Btn {
                                id: dots
                                kind: "subtle"
                                icon: "ui:more"
                                tip: qsTr("More")
                                onClicked: more.openUnder(dots, [
                                    { text: qsTr("Change"), icon: "ui:edit", action: () => { Secrets.forget("rdp:" + row.modelData.address); who.ask(row.modelData, "") } },
                                    { text: qsTr("Remove from this list"), icon: "ui:trash", danger: true, action: () => root.forget(row.modelData) }])
                            }
                        }
                    }
                }
                SetGroup {
                    title: qsTr("The other computer has to allow it")
                    Line { icon: "ui:windows"; title: qsTr("Windows Pro, Education or Enterprise"); note: qsTr("Settings › System › Remote Desktop. Home editions don't have it.") }
                    Line { icon: "ui:terminal"; title: qsTr("Linux"); note: qsTr("GNOME and KDE have Remote Desktop in their settings. For the command line, use ssh in the Terminal.") }
                }
            }
        }
    }
    Menu { id: more }
    Ask {
        id: who
        property var computer: ({})
        function ask(what, wrong) {
            computer = what
            user.text = what.user ?? ""
            secret.text = ""
            name.text = what.name ?? ""
            screen.value = what.screen ?? "window"
            files.on = what.files !== false
            keep.on = true
            open()
            error = wrong
            if (user.text === "") user.take(); else secret.take()
        }
        icon: "ui:monitor"
        title: computer.address ?? ""
        text: qsTr("Sign in with an account of that computer.")
        accept: qsTr("Connect")
        ready: user.text.trim() !== ""
        cardWidth: 480
        onAccepted: {
            const c = Object.assign({}, computer, { user: user.text.trim(), name: name.text.trim(), screen: screen.value, files: files.on })
            root.fresh = root.computers.some(known => known.address === c.address) ? "" : c.address
            root.keep(c)
            if (keep.on)
                Secrets.keep("rdp:" + c.address, qsTr("Remote Desktop: %1").arg(c.name || c.address), secret.text)
            root.connect(c, secret.text)
        }
        Column {
            width: parent.width
            spacing: 10
            Field { id: user; width: parent.width; icon: "ui:user"; hint: qsTr("Name, or DOMAIN\\name"); onAccepted: secret.take() }
            Field { id: secret; width: parent.width; icon: "ui:lock"; hint: qsTr("Password"); secret: true; onAccepted: who.agree() }
            Field { id: name; width: parent.width; icon: "ui:tag"; hint: qsTr("How to call it here (optional)"); onAccepted: who.agree() }
            Item { width: 1; height: 2 }
            Segments { id: screen; value: "window"; options: [{ value: "window", text: qsTr("In a window") }, { value: "full", text: qsTr("Full screen") }, ...(Screens.list.length > 1 ? [{ value: "all", text: qsTr("All displays") }] : [])]; onChosen: v => value = v }
            Line { width: parent.width; title: qsTr("Remember the password"); note: qsTr("Encrypted, in your keyring"); Toggle { id: keep; label: qsTr("Remember the password"); onToggled: v => on = v } }
            Line { width: parent.width; title: qsTr("Share your home folder with it"); Toggle { id: files; label: qsTr("Share your home folder"); onToggled: v => on = v } }
        }
    }
    Ask {
        id: other
        property var computer: ({})
        property string secret
        property string old // the file with the old certificate
        icon: "ui:warning"
        danger: true
        title: qsTr("%1 looks like another computer").arg(computer.name || computer.address)
        text: qsTr("Its certificate is not the one from last time. That is normal after Windows was installed again. It can also mean that somebody is in between and reads along.")
        accept: qsTr("Connect anyway")
        onAccepted: root.connect(other.computer, other.secret, other.old) // “secret” alone is the field of the other window
    }
}
