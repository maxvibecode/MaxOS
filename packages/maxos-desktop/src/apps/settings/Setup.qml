pragma Singleton
import QtQuick
import MaxOS

// Reads and writes one setting: "look" is part of the theme, "pref" is not
QtObject {
    id: root
    property string page: "display"
    property string part: "" // what to show on that page
    signal shown(string page)
    function go(id, where) {
        part = where ?? ""
        page = id
        shown(id)
    }
    function read(look, pref, def) {
        if (look !== "") {
            Theme.radius // every change of the theme reports all of its values
            return Theme.value(look) ?? def
        }
        Prefs.revision
        return pref !== "" ? Prefs.get(pref, def) : def
    }
    function write(look, pref, value) {
        if (look !== "")
            Theme.set(look, value)
        else if (pref !== "")
            Prefs.set(pref, value)
    }
}
