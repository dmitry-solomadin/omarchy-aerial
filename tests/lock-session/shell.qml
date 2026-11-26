import QtQuick
import Quickshell
import "Plugin"

// The real lock service on its own, for tests/lock-session/run. Plugin/ is a copy of
// lock/ whose password check is pointed at a throwaway PAM config, and nothing else.
ShellRoot {
    Service {
        omarchyPath: Quickshell.env("OMARCHY_PATH")
    }
}
