import QtQuick
import MaxOS

// Pictures of an app; a click shows one in full
Item {
    id: root
    property var shots: []
    property int large: -1
    visible: shots.length > 0
    height: 250
    ListView {
        id: strip
        anchors.fill: parent
        orientation: ListView.Horizontal
        spacing: 14
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        cacheBuffer: 900
        model: root.shots
        delegate: Tap {
            id: shot
            required property string modelData
            required property int index
            width: 400
            height: strip.height
            label: qsTr("Picture %1").arg(index + 1)
            ringRadius: Theme.radiusM
            onClicked: { root.large = index; view.forceActiveFocus() }
            Rectangle { anchors.fill: parent; radius: Theme.radiusM; color: Theme.card }
            Picture { anchors.fill: parent; radius: Theme.radiusM; whole: true; source: shot.modelData }
        }
    }
    component Turn: Tap {
        property string icon
        width: 40
        height: 40
        anchors.verticalCenter: parent.verticalCenter
        Rectangle { anchors.fill: parent; radius: 20; color: parent.hovered ? Qt.rgba(0, 0, 0, 0.78) : Qt.rgba(0, 0, 0, 0.58) }
        Icon { anchors.centerIn: parent; name: parent.icon; size: 20; color: "#ffffff" }
    }
    Turn { visible: strip.contentX > 4; anchors { left: parent.left; leftMargin: 10 } icon: "ui:chevron-left"; label: qsTr("Back"); onClicked: slide.go(-1) }
    Turn { visible: strip.contentX + strip.width < strip.contentWidth - 4; anchors { right: parent.right; rightMargin: 10 } icon: "ui:chevron-right"; label: qsTr("Next"); onClicked: slide.go(1) }
    NumberAnimation {
        id: slide
        target: strip
        property: "contentX"
        duration: Theme.ms(220)
        easing.type: Easing.OutCubic
        function go(by) { stop(); to = Math.max(0, Math.min(strip.contentWidth - strip.width, strip.contentX + by * 414)); start() }
    }
    Item {
        id: view
        parent: Window.contentItem
        anchors.fill: parent
        z: 800
        visible: root.large >= 0
        Keys.onEscapePressed: root.large = -1
        Keys.onLeftPressed: if (root.large > 0) root.large--
        Keys.onRightPressed: if (root.large < root.shots.length - 1) root.large++
        Rectangle { anchors.fill: parent; color: Qt.rgba(0, 0, 0, 0.86) }
        MouseArea { anchors.fill: parent; hoverEnabled: true; onClicked: root.large = -1; onWheel: wheel => wheel.accepted = true }
        Picture { anchors { fill: parent; margins: 46 } whole: true; radius: Theme.radiusM; source: view.visible ? root.shots[root.large] ?? "" : "" }
        Turn { visible: root.large > 0; anchors { left: parent.left; leftMargin: 12 } icon: "ui:chevron-left"; label: qsTr("Back"); onClicked: root.large-- }
        Turn { visible: root.large < root.shots.length - 1; anchors { right: parent.right; rightMargin: 12 } icon: "ui:chevron-right"; label: qsTr("Next"); onClicked: root.large++ }
    }
}
