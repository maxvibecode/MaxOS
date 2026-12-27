import QtQuick
import MaxOS

// Opens another page of Settings
Line {
    property string page
    link: true
    onClicked: Setup.go(page)
}
