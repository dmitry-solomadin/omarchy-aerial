import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "."
import "Inspect.js" as Inspect

Item {
    id: root
    property var shell: null
    readonly property string launcherPath: decodeURIComponent(Qt.resolvedUrl("../install-launcher").toString().replace(/^file:\/\//, ""))
    readonly property string launcherToken: Date.now().toString(36) + "-" + Math.random().toString(36).slice(2)
    property string launcherSource: ""
    Component.onDestruction: {
        launcherInstaller.running = false
        if (launcherSource)
            Quickshell.execDetached(["bash", "-c", launcherSource, launcherPath, "remove", launcherToken])
    }
    // Cache the helper before removal can delete the plugin folder. Detached
    // cleanup outlives this service; instance ownership makes reload ordering safe.
    FileView {
        path: root.launcherPath
        onLoaded: root.launcherSource = text()
    }
    Process {
        id: launcherInstaller
        command: ["bash", "-c", root.launcherSource, root.launcherPath, "install", root.launcherToken]
        running: root.launcherSource !== ""
        onExited: (code, status) => {
            if (code !== 0) console.warn("Aerial could not install its launcher entry (exit " + code + ").")
        }
    }
    // Makes sure the screen can still lock, if Aerial's lock screen is the active one.
    // Detached, as it may reload plugins, this one included.
    Timer {
        interval: 15000
        running: true
        onTriggered: Quickshell.execDetached([decodeURIComponent(Qt.resolvedUrl("../bin/aerial").toString().replace("file://", "")), "lock-screen", "check"])
    }
    // Aerial's lock screen, after Set up, goes in once nothing of Aerial's is on
    // screen, as putting it in place reloads every plugin. Detached, as it reloads
    // this one too.
    function finishSetup() {
        Quickshell.execDetached([decodeURIComponent(Qt.resolvedUrl("../bin/aerial").toString().replace("file://", "")), "lock-screen", "finish-setup"])
    }
    Connections {
        target: window
        function onVisibleChanged() { if (!window.visible) root.finishSetup() }
    }
    Component.onCompleted: finishSetup()
    function open() {
        if (window.visible) {
            for (const toplevel of ToplevelManager.toplevels.values)
                if (toplevel.title === window.title) toplevel.activate()
            show()
        } else if (!floatRule.running) {
            floatRule.running = true
        }
    }
    function show() {
        window.visible = true
        window.minimized = false
    }
    // The window floats by its own rule, as a marketplace install adds nothing to the
    // user's config. Hyprland forgets runtime rules when its config reloads, so this is
    // set before every open; being named, it replaces itself rather than piling up.
    // Every Quickshell window shares one class, so it matches the title alone.
    Process {
        id: floatRule
        command: ["hyprctl", "eval", 'hl.window_rule({ name = "io.github.dmitry-solomadin.aerial", enabled = true, '
            + 'match = { title = "^' + window.title + '$" }, float = true, center = true, '
            + 'size = "min(window_w,monitor_w*0.9) min(window_h,monitor_h*0.9)" })']
        // A command that can't start reports no exit, and the window opens either way.
        onRunningChanged: if (!running) root.show()
    }
    AerialWindow { id: window }
    function findItem(name) {
        return Inspect.find(window.contentItem, name)
    }
    IpcHandler {
        target: "io.github.dmitry-solomadin.aerial"
        function open(): void { root.open() }
        function close(): void { window.visible = false }
        // The player asks this when it starts, since only the shell knows the
        // language Omarchy is set to.
        function hourFormat(): string { return AerialStore.hour24 ? "24h" : "12h" }
        function status(): string {
            return JSON.stringify({
                open: window.visible,
                cli: AerialStore.cli,
                mode: AerialStore.mode,
                keptClip: AerialStore.keptClip,
                cycleCategory: AerialStore.cycleCategory,
                clock: AerialStore.clockOn,
                hour24: AerialStore.hour24,
                captions: AerialStore.captions,
                filter: AerialStore.filter,
                selected: AerialStore.selected,
                catalog: AerialStore.clips.length,
                visible: AerialStore.visibleClips.length,
                downloaded: AerialStore.downloadedCount,
                inRotation: AerialStore.cycleCount,
                usedBytes: AerialStore.usedBytes,
                freeBytes: AerialStore.freeBytes,
                activeDownloads: AerialStore.activeDownloads,
                catalogLoading: AerialStore.catalogLoading,
                message: AerialStore.message
            })
        }
        // Development: read or press the UI as text, so a change can be checked
        // without sending key presses to the desktop.
        function dump(name: string): string {
            const item = name ? root.findItem(name) : window.contentItem
            try { return item ? Inspect.text(item) : "no item " + name } catch (error) { return "dump failed: " + error }
        }
        function activate(name: string): string {
            const item = root.findItem(name)
            return !item ? "no item " + name : Inspect.activate(item) ? "activated " + name : name + " is not activatable"
        }
        // Picks an option in a SegmentedControl or Dropdown by its objectName.
        function choose(name: string, value: string): string {
            const item = root.findItem(name)
            const pick = item && (item.activated || item.changed)
            if (typeof pick !== "function") return "no choice " + name
            pick(value)
            return "chose " + value + " in " + name
        }
    }
}
