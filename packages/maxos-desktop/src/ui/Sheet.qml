import QtQuick
import MaxOS

// The tint and light edge of a glass panel
Rectangle {
    property bool dense: false
    color: dense ? Theme.glassMenu : Theme.glass
    radius: Theme.radius
    border { width: 1; color: Theme.line }
    Rectangle {
        x: parent.radius
        y: 0
        width: parent.width - parent.radius * 2
        height: 1
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "transparent" }
            GradientStop { position: 0.5; color: Theme.shine }
            GradientStop { position: 1; color: "transparent" }
        }
    }
}
