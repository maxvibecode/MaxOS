import QtQuick
import MaxOS

// Text in the person's font and colors
Text {
    property int px: Theme.fontSize
    property bool dim: false
    property bool strong: false
    color: dim ? Theme.textDim : Theme.text
    font.family: Theme.font
    font.pixelSize: px
    font.weight: strong ? Font.DemiBold : Font.Normal
    elide: Text.ElideRight
    verticalAlignment: Text.AlignVCenter
    textFormat: Text.PlainText
    renderType: Text.NativeRendering
    linkColor: Theme.accent
}
