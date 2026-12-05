"""Choosing a lock screen, against a stand-in for the shell: python3 tests/test_lock_screen.py

The fake acts like the real thing where it matters: disabling a plugin drops its entry
from shell.json, which is where its settings live. Nothing here touches the real shell.
"""

import json
import os
import shutil
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

AERIAL = Path(__file__).resolve().parent.parent / "bin/aerial"
LOCK_ID = "io.github.dmitry-solomadin.aerial-lock"
EXPLORER_ID = "io.github.sirjul1337.lock-explorer"

FAKE_OMARCHY = r"""#!/bin/bash
config="$HOME/.config/omarchy/shell.json"
log() { echo "omarchy $*" >>"$FAKE_DIR/calls"; }
write() { jq "$@" "$config" >"$config.w" && cat "$config.w" >"$config" && rm -f "$config.w"; }
if [[ $1 == restart ]]; then log "$@"; exit 0; fi
[[ $1 == plugin ]] || exit 1
[[ -n ${FAKE_LIST_DOWN:-} && $2 == list ]] && exit 1
case $2 in
  list)
    plugins="$HOME/.config/omarchy/plugins"
    known="[]"
    [[ -f $plugins/$LOCK_ID/manifest.json ]] && known=$(jq -cn --arg id "$LOCK_ID" '[$id]')
    jq --argjson known "$known" --arg explorer "$EXPLORER_ID" --arg has "${FAKE_NO_EXPLORER:-}" '
      def on($id): any(.plugins[]?; .id == $id);
      . as $c | [{id: "omarchy.lock", enabled: (($c.disabledPlugins // []) | index("omarchy.lock") | not), clonedFrom: ""}]
      + (if $has == "" then [{id: $explorer, enabled: ($c | on($explorer)), clonedFrom: "omarchy.lock"}] else [] end)
      + [$known[] as $k | {id: $k, enabled: ($c | on($k)), clonedFrom: "omarchy.lock"}]
      + [($c.plugins // [])[] | select(.other) | {id: .id, enabled: true, clonedFrom: "omarchy.lock"}]' "$config"
    ;;
  enable)
    log "$@"
    if [[ $3 == omarchy.lock ]]; then
      write '.disabledPlugins = [(.disabledPlugins // [])[] | select(. != "omarchy.lock")]'
    else
      write --arg id "$3" '.plugins = ((.plugins // []) + (if any(.plugins[]?; .id == $id) then [] else [{id: $id}] end))
        | .disabledPlugins = (((.disabledPlugins // []) + ["omarchy.lock"]) | unique)'
    fi
    ;;
  disable)
    [[ -n ${FAKE_SLOW:-} ]] && sleep 1
    log "$@"
    write --arg id "$3" '.plugins = [(.plugins // [])[] | select(.id != $id)]'
    ;;
esac
"""

FAKE_SHELL = r"""#!/bin/bash
config="$HOME/.config/omarchy/shell.json"
echo "shell $*" >>"$FAKE_DIR/calls"
[[ -n ${FAKE_DOWN:-} ]] && exit 1
if [[ $1 == lock ]]; then
  case $2 in
    isLocked)
      [[ -n ${FAKE_NO_ANSWER:-} ]] && exit 1
      [[ -n ${FAKE_LOCKED:-} ]] && echo true || echo false
      ;;
    status)
      # A plugin that fails to load leaves nothing answering.
      # FAKE_BROKEN lists them, separated by commas.
      [[ -n ${FAKE_BROKEN:-} ]] && jq -e --arg ids "$FAKE_BROKEN" '($ids | split(",")) as $broken | any(.plugins[]?; .id as $id | $broken | index($id))' "$config" >/dev/null && exit 1
      [[ -n ${FAKE_ALL_BROKEN:-} ]] && exit 1
      # With FAKE_NEEDS_GOOD, only a copy of Aerial's lock marked GOOD starts.
      [[ -n ${FAKE_NEEDS_GOOD:-} && ! -e $HOME/.config/omarchy/plugins/$LOCK_ID/GOOD ]] &&
        jq -e --arg id "$LOCK_ID" 'any(.plugins[]?; .id == $id)' "$config" >/dev/null && exit 1
      # With FAKE_WRONG, the stock lock still holds the command whatever is enabled.
      [[ -n ${FAKE_WRONG:-} ]] && { echo '{"passwordPam": true}'; exit 0; }
      # Aerial's reports the id stamped into its copy, as the real one does.
      copy=$(sed -n -E 's/^[[:space:]]*readonly property string copyId: "([0-9a-f]*)"$/\1/p' "$HOME/.config/omarchy/plugins/$LOCK_ID/Service.qml" 2>/dev/null)
      [[ -n ${FAKE_STALE_COPY:-} ]] && copy=stale
      jq -c --arg aerial "$LOCK_ID" --arg explorer "$EXPLORER_ID" --arg copy "$copy" '
        def on($id): any(.plugins[]?; .id == $id);
        if on($aerial) then {passwordPam: true, aerial: true, copy: $copy}
        elif on($explorer) then {passwordPam: true, design: "x"}
        else {passwordPam: true} end' "$config"
      ;;
    video) jq -r --arg id "$EXPLORER_ID" '[.plugins[]? | select(.id == $id)][0].video // "none"' "$config" ;;
    clearVideo)
      jq --arg id "$EXPLORER_ID" '(.plugins[]? | select(.id == $id)) |= del(.video)' "$config" >"$config.w" && cat "$config.w" >"$config" && rm -f "$config.w"
      ;;
    setVideo)
      jq --arg id "$EXPLORER_ID" --arg video "$3" '(.plugins[]? | select(.id == $id)) |= (.video = $video)' "$config" >"$config.w" && cat "$config.w" >"$config" && rm -f "$config.w"
      ;;
  esac
fi
exit 0
"""


class LockScreenTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.fake = self.home / "fake"
        self.fake.mkdir()
        (self.fake / "calls").write_text("")
        self.bin = self.home / "bin"
        self.bin.mkdir()
        # The compositor's answer: 0 locked, 1 unlocked, 2 can't tell.
        for name, script in (("omarchy", FAKE_OMARCHY), ("omarchy-shell", FAKE_SHELL), ("hyprctl", "#!/bin/sh\nexit 0\n"),
                             ("notify-send", '#!/bin/sh\necho "notify $*" >>"$FAKE_DIR/calls"\n'),
                             ("omarchy-hyprland-session-locked", "#!/bin/sh\nexit ${FAKE_SESSION:-1}\n")):
            path = self.bin / name
            path.write_text(script)
            path.chmod(0o755)
        self.qml = self.home / "qml/QtMultimedia"
        self.qml.mkdir(parents=True)
        (self.qml / "qmldir").write_text("")
        self.plugins = self.home / ".config/omarchy/plugins"
        self.plugins.mkdir(parents=True)
        self.config = self.home / ".config/omarchy/shell.json"
        explorer = self.plugins / EXPLORER_ID
        explorer.mkdir()
        (explorer / "manifest.json").write_text(json.dumps({"id": EXPLORER_ID, "omarchy": {"clonedFrom": "omarchy.lock"}}))
        self.settings = {"id": EXPLORER_ID, "design": "my-motion3", "keepDisplayOn": True, "clock12": True, "video": "/a/clip.mov"}
        self.write_config({"plugins": [{"id": "predator.other-thing"}, self.settings], "disabledPlugins": ["omarchy.lock"]})
        self.config.chmod(0o600)
        self.env = {**os.environ, "HOME": str(self.home), "PATH": f"{self.bin}:{os.environ['PATH']}",
                    "FAKE_DIR": str(self.fake), "LOCK_ID": LOCK_ID, "EXPLORER_ID": EXPLORER_ID,
                    "AERIAL_QT_QML_DIR": str(self.home / "qml"), "XDG_STATE_HOME": str(self.home / "state"),
                    "XDG_DATA_HOME": str(self.home / "data"), "XDG_CONFIG_HOME": str(self.home / ".config")}

    def write_config(self, value):
        self.config.write_text(json.dumps(value))

    def read_config(self):
        return json.loads(self.config.read_text())

    def aerial(self, *args, **env):
        return subprocess.run([str(AERIAL), *args], env={**self.env, **env}, capture_output=True, text=True, timeout=60)

    def use(self, target, **env):
        return self.aerial("lock-screen", "use", target, **env)

    def status(self, **env):
        return json.loads(self.aerial("lock-screen", "status", **env).stdout)

    def current(self):
        return self.status()["current"]

    def explorer_entry(self):
        return next((entry for entry in self.read_config().get("plugins", []) if entry["id"] == EXPLORER_ID), None)

    def test_status_reports_what_can_be_chosen(self):
        self.assertEqual(self.status(), {"current": "explorer", "explorerInstalled": True, "multimedia": True, "off": False})
        self.assertFalse(self.status(FAKE_NO_EXPLORER="1")["explorerInstalled"])
        self.assertFalse(self.status(AERIAL_QT_QML_DIR="/nowhere")["multimedia"])

    def test_explorer_settings_survive_going_to_aerial_and_back(self):
        self.assertEqual(self.use("aerial").returncode, 0)
        self.assertEqual(self.current(), "aerial")
        self.assertIsNone(self.explorer_entry())
        self.assertEqual(self.use("explorer").returncode, 0)
        self.assertEqual(self.current(), "explorer")
        self.assertEqual(self.explorer_entry(), self.settings)

    def test_explorer_settings_survive_going_to_omarchy_and_back(self):
        self.assertEqual(self.use("omarchy").returncode, 0)
        self.assertEqual(self.current(), "omarchy")
        self.assertEqual(self.use("explorer").returncode, 0)
        self.assertEqual(self.explorer_entry(), self.settings)

    def test_other_plugins_settings_are_left_alone(self):
        self.use("aerial")
        self.use("explorer")
        self.assertIn({"id": "predator.other-thing"}, self.read_config()["plugins"])

    def test_the_settings_file_stays_private(self):
        self.use("omarchy")
        self.use("explorer")
        self.assertEqual(stat.S_IMODE(self.config.stat().st_mode), 0o600)

    def test_aerial_is_a_real_copy_so_it_outlives_this_folder(self):
        self.use("aerial")
        target = self.plugins / LOCK_ID
        self.assertFalse(target.is_symlink())
        for name in ("manifest.json", "Service.qml", "LockView.qml", "ClipPlayer.qml", "FingerprintModel.js"):
            self.assertTrue((target / name).is_file(), name)
        self.assertEqual(list(self.plugins.glob(".*")), [])

    def calls(self):
        return (self.fake / "calls").read_text()

    def test_switching_does_not_write_to_the_plugins_folder_once_installed(self):
        # Writing there makes the shell reload every plugin, closing windows and
        # stopping downloads, so the copy has to stay put between switches.
        self.aerial("install")
        target = self.plugins / LOCK_ID
        self.assertTrue(target.is_dir())
        before = {path: path.stat().st_mtime_ns for path in target.iterdir()}
        (self.fake / "calls").write_text("")
        for choice in ("aerial", "omarchy", "aerial", "explorer"):
            self.assertEqual(self.use(choice).returncode, 0, choice)
        self.assertEqual({path: path.stat().st_mtime_ns for path in target.iterdir()}, before)
        self.assertNotIn("rescanPlugins", self.calls())

    def test_installing_is_not_needed_first(self):
        self.assertFalse((self.plugins / LOCK_ID).exists())
        self.assertEqual(self.use("aerial").returncode, 0)
        self.assertEqual(self.current(), "aerial")

    def test_an_outdated_copy_is_refreshed(self):
        self.use("aerial")
        stale = self.plugins / LOCK_ID / "Service.qml"
        stale.write_text("old")
        self.use("explorer")
        self.use("aerial")
        self.assertNotEqual(stale.read_text(), "old")

    def test_leaving_aerial_keeps_it_disabled(self):
        self.use("aerial")
        self.use("omarchy")
        self.assertTrue((self.plugins / LOCK_ID).is_dir())
        self.assertEqual(self.current(), "omarchy")

    def test_the_wrong_lock_answering_means_it_did_not_work(self):
        # The copy is in place already, as it's only ever replaced under a working lock.
        self.use("aerial")
        self.use("explorer")
        result = self.use("aerial", FAKE_WRONG="1")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.current(), "omarchy")

    def test_installing_while_locked_does_not_touch_the_plugins_folder(self):
        self.aerial("install", FAKE_LOCKED="1")
        self.assertFalse((self.plugins / LOCK_ID).exists())

    # The login shell finds the screensaver shim where ~/.bash_profile says it is,
    # which is the standard data folder.
    def standard_data(self):
        return {"XDG_DATA_HOME": str(self.home / ".local/share")}

    def test_status_says_whether_it_is_the_screensaver(self):
        standard = self.standard_data()
        self.assertEqual(json.loads(self.aerial("status", "--json", **standard).stdout), {"installed": False})
        self.assertEqual(self.aerial("install", **standard).returncode, 0)
        self.assertEqual(json.loads(self.aerial("status", "--json", **standard).stdout), {"installed": True})

    def test_setup_switches_the_lock_straight_away_and_asks_the_window_back(self):
        standard = self.standard_data()
        result = self.aerial("setup", **standard)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(self.aerial("status", "--json", **standard).stdout), {"installed": True})
        self.assertIn("Installed: yes", (self.home / "state/aerial/setup.log").read_text())
        self.assertEqual(self.current(), "aerial")
        self.assertTrue((self.home / "state/aerial/reopen-window").exists())

    def test_installing_makes_aerial_the_lock(self):
        self.write_config({"plugins": [], "disabledPlugins": []})
        self.assertEqual(self.current(), "omarchy")
        result = self.aerial("install")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.current(), "aerial")

    def test_a_first_install_replaces_explorer_and_uninstalling_brings_it_back(self):
        self.assertEqual(self.aerial("install").returncode, 0)
        self.assertEqual(self.current(), "aerial")
        self.assertEqual(self.aerial("uninstall").returncode, 0)
        self.assertEqual(self.current(), "explorer")
        self.assertEqual(self.explorer_entry(), self.settings)

    def test_installing_again_keeps_explorer_once_chosen(self):
        self.aerial("install")
        self.assertEqual(self.use("explorer").returncode, 0)
        self.assertEqual(self.aerial("install").returncode, 0)
        self.assertEqual(self.current(), "explorer")

    def test_installing_again_brings_aerial_back_after_falling_back_to_stock(self):
        self.aerial("install")
        self.aerial("lock-screen", "check", FAKE_BROKEN=LOCK_ID)
        self.assertEqual(self.current(), "omarchy")
        self.assertEqual(self.aerial("install").returncode, 0)
        self.assertEqual(self.current(), "aerial")

    def add_clip(self):
        videos = self.home / "data/aerial/videos"
        videos.mkdir(parents=True, exist_ok=True)
        (videos / "sea.mov").write_text("")
        return str(videos / "sea.mov")

    def test_choosing_explorer_plays_a_clip_in_it(self):
        clip = self.add_clip()
        self.assertEqual(self.use("aerial").returncode, 0)
        self.assertEqual(self.use("explorer").returncode, 0)
        self.assertEqual(self.explorer_entry()["video"], clip)
        self.assertEqual(self.explorer_entry()["design"], "my-motion3")

    def test_turning_it_off_gives_explorer_its_own_video_back(self):
        self.add_clip()
        mine = self.home / "mine.mov"
        mine.write_text("")
        self.write_config({"plugins": [{**self.settings, "video": str(mine)}], "disabledPlugins": ["omarchy.lock"]})
        self.use("aerial")
        self.use("explorer")
        self.assertNotEqual(self.explorer_entry()["video"], str(mine))
        self.assertEqual(self.aerial("lock-screen", "off").returncode, 0)
        self.assertEqual(self.current(), "explorer")
        self.assertEqual(self.explorer_entry()["video"], str(mine))

    def test_turning_it_off_returns_to_explorer_with_its_settings(self):
        self.aerial("install")
        self.assertEqual(self.aerial("lock-screen", "off").returncode, 0)
        self.assertEqual(self.current(), "explorer")
        self.assertEqual(self.explorer_entry(), self.settings)
        self.assertTrue(self.status()["off"])

    def test_turning_it_off_returns_to_stock_when_that_was_there(self):
        self.write_config({"plugins": [], "disabledPlugins": []})
        self.aerial("install")
        self.assertEqual(self.aerial("lock-screen", "off").returncode, 0)
        self.assertEqual(self.current(), "omarchy")

    def test_installing_again_leaves_it_off(self):
        self.write_config({"plugins": [], "disabledPlugins": []})
        self.aerial("install")
        self.aerial("lock-screen", "off")
        self.assertEqual(self.aerial("install").returncode, 0)
        self.assertEqual(self.current(), "omarchy")

    def test_choosing_a_lock_in_the_window_turns_it_back_on(self):
        self.aerial("install")
        self.aerial("lock-screen", "off")
        self.assertEqual(self.use("aerial").returncode, 0)
        self.assertFalse(self.status()["off"])
        self.assertEqual(self.current(), "aerial")

    def test_installing_without_the_video_module_leaves_the_lock_alone(self):
        result = self.aerial("install", AERIAL_QT_QML_DIR="/nowhere")
        self.assertEqual(result.returncode, 0)
        self.assertIn("qt6-multimedia", result.stdout)
        self.assertEqual(self.current(), "explorer")

    def test_installing_with_the_shell_down_leaves_the_lock_alone(self):
        # A switch the shell can't confirm would fall back to stock.
        result = self.aerial("install", FAKE_DOWN="1")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.current(), "explorer")
        self.assertEqual(self.explorer_entry(), self.settings)

    def test_installing_leaves_another_lock_plugin_alone(self):
        self.write_config({"plugins": [{"id": "someone.lock", "other": True}], "disabledPlugins": ["omarchy.lock"]})
        self.assertEqual(self.aerial("install").returncode, 0)
        self.assertEqual(self.current(), "someone.lock")

    def test_reinstalling_leaves_no_more_backups(self):
        bindings = self.home / ".config/hypr/bindings.lua"
        bindings.parent.mkdir(parents=True)
        bindings.write_text("-- mine\n")
        self.aerial("install")
        self.aerial("install")
        self.assertEqual(len(list(bindings.parent.glob("bindings.lua.bak.*"))), 1)
        self.assertEqual(bindings.read_text().count(">>> aerial screensaver"), 1)
        self.assertIn("-- mine", bindings.read_text())

    def test_never_switches_while_locked(self):
        before = self.config.read_text()
        result = self.use("aerial", FAKE_LOCKED="1")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["event"], "error")
        self.assertEqual(self.config.read_text(), before)
        self.assertFalse((self.plugins / LOCK_ID).exists())

    def test_choosing_what_is_active_does_nothing(self):
        (self.fake / "calls").write_text("")
        self.assertEqual(self.use("explorer").returncode, 0)
        self.assertNotIn("omarchy plugin", (self.fake / "calls").read_text())

    def test_explorer_needs_to_be_installed(self):
        self.use("omarchy")
        result = self.use("explorer", FAKE_NO_EXPLORER="1")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.current(), "omarchy")

    def test_aerial_needs_the_video_module(self):
        result = self.use("aerial", AERIAL_QT_QML_DIR="/nowhere")
        self.assertEqual(result.returncode, 1)
        self.assertIn("qt6-multimedia", json.loads(result.stdout)["message"])
        self.assertEqual(self.current(), "explorer")

    def test_a_lock_that_fails_to_start_puts_the_previous_one_back(self):
        result = self.use("aerial", FAKE_BROKEN=LOCK_ID)
        self.assertEqual(result.returncode, 1)
        message = json.loads(result.stdout.splitlines()[-1])
        self.assertEqual(message["event"], "error")
        self.assertIn("omarchy restart shell", message["message"])
        self.assertEqual(self.current(), "explorer")
        self.assertEqual(self.explorer_entry(), self.settings)
        self.assertNotIn(LOCK_ID, [entry["id"] for entry in self.read_config()["plugins"]])

    def test_when_the_previous_lock_fails_too_stock_takes_over(self):
        self.use("aerial")
        self.use("explorer")
        result = self.use("aerial", FAKE_BROKEN=f"{LOCK_ID},{EXPLORER_ID}")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.current(), "omarchy")
        self.assertEqual(self.use("explorer").returncode, 0)
        self.assertEqual(self.explorer_entry(), self.settings)

    def test_never_switches_when_it_cannot_tell_whether_the_session_is_locked(self):
        for session in ("0", "2"):
            result = self.use("aerial", FAKE_NO_ANSWER="1", FAKE_SESSION=session)
            self.assertEqual(result.returncode, 1, session)
            self.assertEqual(self.current(), "explorer", session)
            self.assertFalse((self.plugins / LOCK_ID).exists(), session)

    def test_with_no_lock_answering_the_compositor_decides(self):
        # A lock that stopped loading answers nothing, and stock still has to come back.
        self.use("aerial")
        result = self.use("omarchy", FAKE_NO_ANSWER="1", FAKE_SESSION="1")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.current(), "omarchy")

    def test_when_no_lock_answers_after_a_failed_switch_it_says_so(self):
        self.use("aerial")
        self.use("explorer")
        result = self.use("aerial", FAKE_ALL_BROKEN="1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("aerial lock-screen recover", json.loads(result.stdout.splitlines()[-1])["message"])
        self.assertIn("notify -u critical", (self.fake / "calls").read_text())
        self.assertEqual(self.current(), "explorer", "the previous lock is left on")
        self.assertEqual(self.explorer_entry(), self.settings)

    def test_installing_leaves_someone_elses_aerial_command_alone(self):
        standard = self.standard_data()
        bin_dir = self.home / ".local/bin"
        bin_dir.mkdir(parents=True)
        (bin_dir / "aerial").write_text("#!/bin/sh\n")
        self.assertEqual(self.aerial("install", **standard).returncode, 0)
        self.assertEqual((bin_dir / "aerial").read_text(), "#!/bin/sh\n")
        self.assertEqual(self.aerial("uninstall", **standard).returncode, 0)
        self.assertTrue((bin_dir / "aerial").exists())

        (bin_dir / "aerial").unlink()
        (bin_dir / "aerial").symlink_to("/usr/bin/true")
        self.aerial("install", **standard)
        self.aerial("uninstall", **standard)
        self.assertEqual(os.readlink(bin_dir / "aerial"), "/usr/bin/true")

    def test_installing_links_its_command_and_uninstalling_removes_only_that(self):
        standard = self.standard_data()
        link = self.home / ".local/bin/aerial"
        self.assertEqual(self.aerial("install", **standard).returncode, 0)
        self.assertEqual(link.resolve(), AERIAL.resolve())
        self.assertEqual(self.aerial("uninstall", **standard).returncode, 0)
        self.assertFalse(link.is_symlink())

    def outdated_aerial(self):
        """Aerial's lock active, with a copy that differs from this version's."""
        self.use("aerial")
        (self.plugins / LOCK_ID / "GOOD").write_text("")
        (self.fake / "calls").write_text("")

    def test_an_update_hands_over_and_back_so_the_lock_in_use_is_never_rewritten(self):
        self.outdated_aerial()
        self.assertEqual(self.aerial("install").returncode, 0)
        self.assertFalse((self.plugins / LOCK_ID / "GOOD").exists(), "updated")
        self.assertEqual(self.current(), "aerial")
        calls = (self.fake / "calls").read_text()
        self.assertLess(calls.index(f"omarchy plugin disable {LOCK_ID}"), calls.index(f"omarchy plugin enable {LOCK_ID}"))
        self.assertEqual(self.explorer_entry(), None)

    def test_an_update_that_does_not_start_leaves_the_lock_before_it(self):
        self.outdated_aerial()
        result = self.aerial("install", FAKE_NEEDS_GOOD="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.current(), "explorer")
        self.assertEqual(self.explorer_entry(), self.settings)
        self.assertIn("didn't start", result.stdout)

    def test_an_older_copy_still_running_does_not_count_as_the_update(self):
        self.outdated_aerial()
        self.aerial("install", FAKE_STALE_COPY="1")
        self.assertEqual(self.current(), "explorer")

    def test_an_update_with_the_shell_not_answering_changes_nothing(self):
        self.outdated_aerial()
        self.aerial("install", FAKE_DOWN="1")
        self.assertTrue((self.plugins / LOCK_ID / "GOOD").exists())
        self.assertEqual(self.current(), "aerial")

    def test_the_copy_is_not_replaced_unless_another_lock_is_confirmed_working(self):
        self.use("aerial")
        self.use("explorer")
        (self.plugins / LOCK_ID / "GOOD").write_text("")
        self.aerial("install", FAKE_BROKEN=EXPLORER_ID)
        self.assertTrue((self.plugins / LOCK_ID / "GOOD").exists())

    def test_uninstalling_without_knowing_the_lock_changes_nothing(self):
        self.use("aerial")
        result = self.aerial("uninstall", FAKE_LIST_DOWN="1")
        self.assertEqual(result.returncode, 1)
        self.assertTrue((self.plugins / LOCK_ID / "manifest.json").exists())
        self.assertEqual(self.current(), "aerial")

    def test_turning_it_off_without_knowing_the_lock_changes_nothing(self):
        self.use("aerial")
        self.assertEqual(self.aerial("lock-screen", "off", FAKE_LIST_DOWN="1").returncode, 1)
        self.assertEqual(self.current(), "aerial")
        self.assertFalse((self.home / "state/aerial/lock-aerial-off").exists())

    def test_an_update_while_aerial_is_not_in_use_just_replaces_it(self):
        self.use("aerial")
        self.use("explorer")
        (self.plugins / LOCK_ID / "GOOD").write_text("")
        self.assertEqual(self.aerial("install").returncode, 0)
        self.assertFalse((self.plugins / LOCK_ID / "GOOD").exists())
        self.assertEqual(self.current(), "explorer")

    def test_explorer_settings_are_still_kept_after_a_failed_switch(self):
        self.use("aerial", FAKE_BROKEN=LOCK_ID)
        self.assertEqual(self.use("explorer").returncode, 0)
        self.assertEqual(self.explorer_entry(), self.settings)

    def test_a_different_lock_plugin_is_replaced_too(self):
        self.write_config({"plugins": [{"id": "someone.lock", "other": True}], "disabledPlugins": ["omarchy.lock"]})
        self.assertEqual(self.current(), "someone.lock")
        self.assertEqual(self.use("aerial").returncode, 0)
        self.assertEqual(self.current(), "aerial")

    def test_recover_restores_omarchy_without_the_shell(self):
        self.use("aerial")
        self.assertEqual(self.current(), "aerial")
        result = self.aerial("lock-screen", "recover", FAKE_DOWN="1")
        self.assertEqual(result.returncode, 0)
        config = self.read_config()
        self.assertNotIn(LOCK_ID, [entry["id"] for entry in config["plugins"]])
        self.assertNotIn("omarchy.lock", config.get("disabledPlugins", []))
        self.assertFalse((self.plugins / LOCK_ID).exists())
        self.assertIn("omarchy restart shell", (self.fake / "calls").read_text())

    def test_a_switch_finishes_even_if_whoever_started_it_is_killed(self):
        # A plugin reload kills processes the shell started, and this one causes reloads.
        started = subprocess.Popen([str(AERIAL), "lock-screen", "use", "aerial"], env={**self.env, "FAKE_SLOW": "1"},
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.4)
        self.assertIsNone(started.poll(), "it should still have been running")
        started.kill()
        started.wait()
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and self.current() != "aerial":
            time.sleep(0.2)
        self.assertEqual(self.current(), "aerial")
        self.assertIn("omarchy plugin enable " + LOCK_ID, self.calls())

    def test_check_leaves_a_working_lock_alone(self):
        self.use("aerial")
        self.assertEqual(self.aerial("lock-screen", "check").returncode, 0)
        self.assertEqual(self.current(), "aerial")
        self.assertNotIn("notify", self.calls())

    def test_check_puts_stock_back_if_the_lock_stopped_loading(self):
        self.use("aerial")
        self.assertEqual(self.aerial("lock-screen", "check", FAKE_BROKEN=LOCK_ID).returncode, 0)
        self.assertEqual(self.current(), "omarchy")
        self.assertIn("notify", self.calls())

    def test_check_has_no_opinion_about_other_locks(self):
        (self.fake / "calls").write_text("")
        self.assertEqual(self.aerial("lock-screen", "check", FAKE_BROKEN=EXPLORER_ID).returncode, 0)
        self.assertEqual(self.current(), "explorer")
        self.assertNotIn("omarchy plugin", self.calls())

    def test_recover_keeps_explorer_settings_when_explorer_is_the_broken_one(self):
        result = self.aerial("lock-screen", "recover", FAKE_DOWN="1")
        self.assertEqual(result.returncode, 0)
        self.assertIsNone(self.explorer_entry())
        self.assertNotIn("omarchy.lock", self.read_config().get("disabledPlugins", []))
        self.assertEqual(self.use("explorer").returncode, 0)
        self.assertEqual(self.explorer_entry(), self.settings)

    def test_recover_does_not_lose_settings_already_kept_aside(self):
        self.use("aerial")
        self.assertEqual(self.aerial("lock-screen", "recover", FAKE_DOWN="1").returncode, 0)
        self.assertEqual(self.current(), "omarchy")
        self.assertEqual(self.use("explorer").returncode, 0)
        self.assertEqual(self.explorer_entry(), self.settings)

    def test_explorer_settings_survive_it_failing_to_come_back(self):
        self.use("aerial")
        result = self.use("explorer", FAKE_BROKEN=EXPLORER_ID)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.current(), "aerial")
        self.assertEqual(self.use("explorer").returncode, 0)
        self.assertEqual(self.explorer_entry(), self.settings)

    def test_uninstalling_returns_to_the_lock_it_replaced(self):
        self.use("aerial")
        self.assertEqual(self.aerial("uninstall").returncode, 0)
        self.assertEqual(self.current(), "explorer")
        self.assertEqual(self.explorer_entry(), self.settings)
        self.assertFalse((self.plugins / LOCK_ID).exists())

    def test_uninstalling_from_stock_returns_to_stock(self):
        self.write_config({"plugins": [], "disabledPlugins": []})
        self.use("aerial")
        self.assertEqual(self.aerial("uninstall").returncode, 0)
        self.assertEqual(self.current(), "omarchy")
        self.assertFalse((self.plugins / LOCK_ID).exists())

    def test_uninstalling_never_leaves_nothing_to_lock_with(self):
        # The lock it came from has gone since, so only stock is left to go to.
        self.use("aerial")
        result = self.aerial("uninstall", FAKE_NO_EXPLORER="1")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.current(), "omarchy")

    def test_uninstalling_while_locked_changes_nothing(self):
        self.use("aerial")
        result = self.aerial("uninstall", FAKE_LOCKED="1")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.current(), "aerial")
        self.assertTrue((self.plugins / LOCK_ID).is_dir())


class PlaylistTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.data = root / "data/aerial"
        self.videos = self.data / "videos"
        self.videos.mkdir(parents=True)
        self.conf = root / "config/aerial/aerial.conf"
        self.conf.parent.mkdir(parents=True)
        for name in ("sea-1.mov", "city-2.mov", "mine.mp4", "half.mov.part", "notes.txt"):
            (self.videos / name).write_bytes(b"x")
        (self.data / "catalog.json").write_text(json.dumps({"clips": {
            "sea-1.mov": {"category": "Space", "pois": {"30": "Later", "0": "First", "bad": "No"}},
            "city-2.mov": {"category": "Cities", "pois": {}},
        }}))
        self.env = {**os.environ, "XDG_DATA_HOME": str(root / "data"), "XDG_CONFIG_HOME": str(root / "config"),
                    "XDG_CACHE_HOME": str(root / "cache")}

    def playlist(self, config=None, clock="12h"):
        if config is not None:
            self.conf.write_text(config)
        script = AERIAL.parent.parent / "lib/aerial-fetch.py"
        result = subprocess.run(["python3", "-I", str(script), "--playlist", "--clock-format", clock], env=self.env, capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def names(self, report):
        return sorted(Path(clip["path"]).name for clip in report["clips"])

    def test_cycling_plays_everything_but_partial_and_other_files(self):
        self.assertEqual(self.names(self.playlist()), ["city-2.mov", "mine.mp4", "sea-1.mov"])

    def test_a_link_in_the_videos_folder_is_never_played(self):
        outside = self.data / "outside.mov"
        outside.write_bytes(b"x")
        (self.videos / "link-3.mov").symlink_to(outside)
        (self.videos / "inside-4.mov").symlink_to(self.videos / "sea-1.mov")
        self.assertEqual(self.names(self.playlist()), ["city-2.mov", "mine.mp4", "sea-1.mov"])
        self.assertEqual(self.names(self.playlist("mode=one\nclip=link-3.mov\n")), ["city-2.mov", "mine.mp4", "sea-1.mov"])

    def test_a_looping_clip_is_the_only_one(self):
        self.assertEqual(self.names(self.playlist("mode=one\nclip=city-2.mov\n")), ["city-2.mov"])

    def test_a_looping_clip_that_is_gone_means_cycling(self):
        self.assertEqual(len(self.playlist("mode=one\nclip=gone-9.mov\n")["clips"]), 3)

    def test_categories_limit_cycling_but_keep_your_own_videos(self):
        self.assertEqual(self.names(self.playlist("categories=Space\n")), ["mine.mp4", "sea-1.mov"])

    def test_captions_are_in_time_order_and_bad_entries_dropped(self):
        report = self.playlist("mode=one\nclip=sea-1.mov\n")
        self.assertEqual(report["clips"][0]["pois"], [{"time": 0, "text": "First"}, {"time": 30, "text": "Later"}])

    def test_the_clock_and_captions_follow_settings(self):
        self.assertEqual(self.playlist("", clock="24h")["clock"], "24h")
        self.assertEqual(self.playlist("clock=off\n")["clock"], "off")
        self.assertIs(self.playlist("captions=no\n")["captions"], False)

    def test_no_clips_means_an_empty_list(self):
        for path in self.videos.iterdir():
            path.unlink()
        self.assertEqual(self.playlist()["clips"], [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
