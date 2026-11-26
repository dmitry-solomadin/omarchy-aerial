import QtQuick
import Quickshell
import QtTest
import "Plugin"

// Runs the real lock view offscreen and reports what it does, for
// tests/test_lock_view.py. It never locks anything: this is only the view, with no
// session lock or authentication behind it, and its input can't reach the desktop.
ShellRoot {
    id: root
    property var results: ({})
    property string submitted: ""
    TestEvent { id: events }

    FloatingWindow {
        id: win
        visible: true
        implicitWidth: 1280
        implicitHeight: 720
        color: "black"

        LockView {
            id: view
            anchors.fill: parent
            inputEnabled: true
            loadBackground: true
            clipsPlaying: true
            clockFormat: "12h"
            captionsOn: true
            onPasswordTextEdited: password => view.passwordText = password
            onSubmitPassword: password => root.submitted = password
        }
    }

    function clip(path) { return [{path: path, pois: [{time: 0, text: "Caption"}]}] }
    function snapshot() {
        return {shown: view.fieldShown, playing: view.clipsShowing, failed: view.clipsFailed, focus: win.contentItem.Window.activeFocusItem !== null, typed: view.passwordText}
    }
    function note(name) { results[name] = snapshot() }
    function player() {
        function walk(item) {
            for (const child of item.children) {
                if (child.clockText !== undefined) return child
                const found = walk(child)
                if (found) return found
            }
            return null
        }
        return walk(view)
    }
    // Reads both formats against one instant, so the minute can't turn over between.
    function noteClock() {
        const item = player()
        view.clockFormat = "12h"
        const twelve = item.clockText
        view.clockFormat = "24h"
        const twentyFour = item.clockText
        view.clockFormat = "12h"
        results.clock = {twelve: twelve, twentyFour: twentyFour, hours: item.now.getHours(), minutes: item.now.getMinutes()}
    }

    property int step: 0
    readonly property var steps: [
        {wait: 800, run: () => { note("noClips"); view.clips = clip("/nonexistent/clip.mov") }},
        {wait: 2500, run: () => { note("badClip"); view.clipsFailed = false; view.clips = [] }},
        {wait: 300, run: () => { view.clips = clip(Quickshell.env("CLIP")) }},
        // Long enough for playback to begin and any early activity to time out.
        {wait: 11500, run: () => { note("playingIdle"); noteClock(); events.mouseMove(win.contentItem, 200, 200, -1, Qt.NoButton, Qt.NoModifier); events.mouseMove(win.contentItem, 300, 300, -1, Qt.NoButton, Qt.NoModifier) }},
        {wait: 400, run: () => { note("afterMouseMove") }},
        {wait: 11000, run: () => { note("afterTimeout"); view.failureMessage = "Wrong password"; }},
        {wait: 200, run: () => { note("withFailure"); view.failureMessage = ""; view.authenticatingPassword = true }},
        {wait: 200, run: () => { note("whileChecking"); view.authenticatingPassword = false; view.passwordText = "abc" }},
        {wait: 200, run: () => { note("withTextEntered"); view.passwordText = ""; view.clipsPlaying = false }},
        {wait: 400, run: () => { note("pausedStillQuiet"); view.clipsPlaying = true; view.clips = [] }},
        {wait: 400, run: () => { note("clipsGone"); view.inputEnabled = false; view.clips = clip(Quickshell.env("CLIP")) }},
        {wait: 1500, run: () => {
            note("previewShowsField")
            const service = Qt.createComponent("Plugin/Service.qml", Component.PreferSynchronous)
            results.serviceCompiles = {ready: service.status === Component.Ready, error: service.errorString()}
        }}
    ]
    // Each step's wait is the time before it runs.
    Timer {
        id: ticker
        running: true
        interval: root.steps[0].wait
        onTriggered: {
            root.steps[root.step++].run()
            if (root.step >= root.steps.length) {
                console.log("RESULT " + JSON.stringify(root.results))
                Qt.quit()
                return
            }
            interval = root.steps[root.step].wait
            restart()
        }
    }
}
