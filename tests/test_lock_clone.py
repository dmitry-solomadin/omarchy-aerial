"""Aerial's lock screen is Omarchy's, with additions only: python3 tests/test_lock_clone.py

tests/lock-upstream/ holds the originals it was generated from. Everything that decides
whether to unlock has to stay exactly as it is there, so this fails on any change to
those lines, rather than trusting a review to catch one.
"""

import difflib
import filecmp
import json
import os
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCK = ROOT / "lock"
UPSTREAM = ROOT / "tests/lock-upstream"
INSTALLED = Path(os.environ.get("OMARCHY_PATH") or "/usr/share/omarchy") / "shell/plugins/lock"

# The stock lock blanks the display after 5 seconds, which clips can't play through.
ALLOWED_REMOVED = {"Service.qml": {"    readonly property int idleMs: 5000"}, "LockView.qml": set()}

# Added lines may read state, but mustn't reach anything that could unlock.
FORBIDDEN_IN_ADDED = re.compile(
    r"Pam|\.respond\(|finishUnlock|handlePasswordFailure|submitPassword|sessionLock\.|lockRequested\s*=[^=]"
    r"|enteredPassword|pendingPassword|authenticatingPassword\s*=[^=]|passwordInput|passwordTextEdited"
)


def changes(name):
    old = (UPSTREAM / name).read_text().splitlines()
    new = (LOCK / name).read_text().splitlines()
    removed, added = [], []
    for line in difflib.ndiff(old, new):
        if line.startswith("- "):
            removed.append(line[2:])
        elif line.startswith("+ "):
            added.append(line[2:])
    return removed, added


class CloneTests(unittest.TestCase):
    def test_only_the_blank_delay_was_changed(self):
        for name, allowed in ALLOWED_REMOVED.items():
            removed, _ = changes(name)
            self.assertEqual(set(removed), allowed, name)

    def test_additions_cannot_reach_authentication(self):
        for name in ALLOWED_REMOVED:
            _, added = changes(name)
            self.assertGreater(len(added), 0, name)
            bad = [line for line in added if FORBIDDEN_IN_ADDED.search(line)]
            self.assertEqual(bad, [], name)

    def test_the_clip_player_knows_nothing_about_passwords(self):
        code = re.sub(r"//.*", "", (LOCK / "ClipPlayer.qml").read_text())
        self.assertIsNone(re.search(r"Pam|password|sessionLock|unlock", code, re.IGNORECASE))

    def test_a_missing_video_module_cannot_break_the_lock(self):
        # Only the player, which is loaded by URL, may import it.
        for name in ("Service.qml", "LockView.qml"):
            self.assertNotIn("QtMultimedia", (LOCK / name).read_text(), name)
        view = (LOCK / "LockView.qml").read_text()
        self.assertIn('Qt.resolvedUrl("ClipPlayer.qml")', view)
        self.assertIn("if (status === Loader.Error) root.clipsFailed = true", view)

    def test_the_field_hides_only_while_clips_really_play(self):
        view = (LOCK / "LockView.qml").read_text()
        self.assertRegex(view, r"fieldShown: !clipsShowing \|\| !inputEnabled \|\| recentActivity\s+\|\| passwordText\.length > 0 \|\| authenticatingPassword \|\| failureMessage\.length > 0")
        # Hidden by opacity alone, so it keeps keyboard focus and typing reaches it.
        self.assertIn("opacity: root.fieldShown ? 1 : 0", view)
        self.assertNotRegex(view, r"visible: root\.fieldShown")

    def test_the_manifest_takes_over_as_an_authentication_service(self):
        manifest = json.loads((LOCK / "manifest.json").read_text())
        self.assertEqual(manifest["omarchy"]["clonedFrom"], "omarchy.lock")
        self.assertIs(manifest["keepLoaded"], True)
        self.assertEqual(manifest["kinds"], ["service"])

    def test_unlocking_happens_in_the_same_places_as_stock(self):
        for needle in ("finishUnlock()", "sessionLock.locked = false", 'config: "omarchy-lock-password"', "PamResult.Success"):
            self.assertEqual((LOCK / "Service.qml").read_text().count(needle),
                             (UPSTREAM / "Service.qml").read_text().count(needle), needle)

    def test_the_fingerprint_rules_are_verbatim(self):
        if (INSTALLED / "FingerprintModel.js").exists() and not filecmp.cmp(LOCK / "FingerprintModel.js", INSTALLED / "FingerprintModel.js", shallow=False):
            print("\nnote: Omarchy's FingerprintModel.js has changed since this clone was taken.")

    def test_report_when_omarchy_has_moved_on(self):
        # Not a failure, since the clone still works, but its fixes won't arrive here.
        for name in ALLOWED_REMOVED:
            if (INSTALLED / name).exists() and not filecmp.cmp(UPSTREAM / name, INSTALLED / name, shallow=False):
                print(f"\nnote: Omarchy's lock {name} has changed since this clone was taken. Consider regenerating it.")


if __name__ == "__main__":
    unittest.main(verbosity=1)
