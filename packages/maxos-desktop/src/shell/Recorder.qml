pragma Singleton
import QtQuick
import MaxOS

// Records the display into a video file, until the button in the taskbar is pressed
Item {
    id: root
    readonly property bool on: job.running
    property int seconds: 0
    property string file
    function start(place, sound) {
        if (on)
            return
        file = Look.newVideo()
        seconds = 0
        job.run(["wf-recorder", "-g", place, "-c", "libx264", "-p", "preset=veryfast", "-p", "crf=22", "-x", "yuv420p", "-f", file].concat(sound ? ["--audio=" + Audio.monitor] : []))
    }
    function stop() { job.stop() }
    Timer { interval: 1000; repeat: true; running: root.on; onTriggered: root.seconds++ }
    Job {
        id: job
        onFinished: (code, output, error) => {
            if (root.seconds > 0)
                Notifications.tell(qsTr("Recording saved"), root.file.split("/").pop(), "org.maxos.Screenshot", [{ key: "openfile:" + root.file, label: qsTr("Play") }, { key: "showfile:" + root.file, label: qsTr("Show in Files") }])
            else
                Notifications.tell(qsTr("The recording did not start"), error.trim().split("\n").pop(), "dialog-error")
        }
    }
}
