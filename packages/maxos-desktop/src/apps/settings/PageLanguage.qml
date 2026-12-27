import QtQuick
import MaxOS

SetPage {
    id: root
    title: qsTr("Language and region")
    property var all: []
    Component.onCompleted: all = Region.languages()
    readonly property string language: Region.language.replace("utf8", "UTF-8")
    readonly property string formats: Region.formats.replace("utf8", "UTF-8")
    function nameOf(code) { return all.find(l => l.value === code)?.text ?? code }
    function use(language, formats) {
        const missing = [language, formats].filter((c, i, l) => l.indexOf(c) === i && !Region.installed(c))
        if (missing.length === 0) {
            Region.setLanguage(language, formats)
            later.open()
            return
        }
        prepare.language = language
        prepare.formats = formats
        prepare.run(["locale"].concat(missing))
    }
    SetGroup {
        Line { icon: "ui:language"; title: qsTr("Language of apps"); note: prepare.running ? qsTr("Preparing…") : qsTr("Changes the next time you sign in. The windows of MaxOS itself are in English for now."); Btn { text: root.nameOf(root.language); busy: prepare.running; onClicked: { pick.formats = false; pick.open() } } }
        Line { icon: "ui:calendar"; title: qsTr("Dates, numbers and money"); note: Region.example(root.formats); Btn { text: root.nameOf(root.formats); onClicked: { pick.formats = true; pick.open() } } }
        SetLink { page: "keyboard"; icon: "ui:keyboard"; title: qsTr("Keyboard layout") }
        SetLink { page: "time"; icon: "ui:clock"; title: qsTr("Date and time") }
    }
    Job { id: prepare; property string language; property string formats; admin: true; onFinished: (code, output, error) => { if (code === 0) { Region.setLanguage(language, formats); later.open() } else if (code !== 126) { bad.text = error || output; bad.open() } } }
    Ask { id: later; icon: "ui:check-circle"; title: qsTr("Sign in again to use it"); text: qsTr("Open apps keep their language until then."); accept: qsTr("Sign out now"); cancel: qsTr("Later"); onAccepted: Session.logOut() }
    Ask { id: bad; title: qsTr("The language could not be prepared"); cancel: "" }
    Ask {
        id: pick
        property bool formats: false
        function take(value) { // closing empties the list, and the entry that was clicked is gone with it
            close()
            formats ? root.use(root.language, value) : root.use(value, root.formats === root.language ? value : root.formats)
        }
        icon: "ui:language"
        title: formats ? qsTr("Dates, numbers and money") : qsTr("Language of apps")
        accept: qsTr("Close")
        cancel: ""
        onOpened: languages.start()
        PickList {
            id: languages
            hint: qsTr("Find a language")
            room: 320
            atOnce: true
            all: root.all.map(l => ({ value: l.value, text: l.text, note: l.english, also: l.english }))
            mark: pick.formats ? root.formats : root.language
            onTaken: value => pick.take(value)
        }
    }
}
