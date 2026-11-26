"""The real lock view, offscreen, with Omarchy's real kit: python3 tests/test_lock_view.py

The rule that matters: the password field is hidden only while clips are really
playing and nobody is there. Anything else has to leave it on screen.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHELL = Path(os.environ.get("OMARCHY_PATH") or "/usr/share/omarchy") / "shell"


@unittest.skipUnless(shutil.which("quickshell") and (SHELL / "Commons").exists(), "needs Quickshell and Omarchy's shell")
class LockViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        work = Path(cls.tmp.name)
        tree = work / "root"
        tree.mkdir()
        (tree / "Commons").symlink_to(SHELL / "Commons")
        (tree / "Ui").symlink_to(SHELL / "Ui")
        (tree / "Plugin").symlink_to(ROOT / "lock")
        shutil.copy(ROOT / "tests/lock-view/shell.qml", tree / "shell.qml")
        clip = work / "clip.mov"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=navy:s=320x180:d=60:r=10",
                        "-c:v", "mpeg4", "-y", str(clip)], check=True, timeout=60)
        env = {**os.environ, "CLIP": str(clip), "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
               "XDG_CONFIG_HOME": str(work / "config"), "XDG_STATE_HOME": str(work / "state")}
        run = subprocess.run(["quickshell", "-n", "-p", str(tree / "shell.qml")], env=env, capture_output=True, text=True, timeout=90)
        cls.log = re.sub(r"\x1b\[[0-9;]*m", "", run.stdout + run.stderr)
        match = re.search(r"RESULT (\{.*\})", cls.log)
        cls.results = json.loads(match[1]) if match else None

    def state(self, name):
        self.assertIsNotNone(self.results, self.log[-2000:])
        return self.results[name]

    def test_without_clips_the_field_shows(self):
        self.assertTrue(self.state("noClips")["shown"])

    def test_a_clip_that_cannot_play_leaves_the_field_showing(self):
        state = self.state("badClip")
        self.assertTrue(state["failed"])
        self.assertTrue(state["shown"])

    def test_the_field_steps_aside_while_clips_play_and_nobody_is_there(self):
        state = self.state("playingIdle")
        self.assertTrue(state["playing"])
        self.assertFalse(state["shown"])

    def test_it_stays_focused_while_hidden_so_typing_reaches_it(self):
        self.assertTrue(self.state("playingIdle")["focus"])

    def test_the_mouse_brings_it_back_and_it_steps_aside_again(self):
        self.assertTrue(self.state("afterMouseMove")["shown"])
        self.assertFalse(self.state("afterTimeout")["shown"])

    def test_failures_checking_and_typed_text_all_keep_it_on_screen(self):
        for name in ("withFailure", "whileChecking", "withTextEntered"):
            self.assertTrue(self.state(name)["shown"], name)

    def test_when_clips_stop_being_available_it_comes_back(self):
        self.assertTrue(self.state("clipsGone")["shown"])

    def test_a_preview_always_shows_it(self):
        self.assertTrue(self.state("previewShowsField")["shown"])

    def test_the_clock_is_really_twelve_hour_when_set_to_be(self):
        # To Qt, "h" without an AM/PM marker prints 24-hour time.
        clock = self.results["clock"]
        hours, minutes = clock["hours"], clock["minutes"]
        self.assertEqual(clock["twelve"], f"{hours % 12 or 12}:{minutes:02d}")
        self.assertEqual(clock["twentyFour"], f"{hours:02d}:{minutes:02d}")

    def test_the_lock_service_compiles_with_the_real_kit(self):
        # The offscreen platform has no layer shell, so getting as far as the preview
        # window means everything before it loaded. Anything else is a real error.
        compiled = self.results["serviceCompiles"]
        self.assertTrue(compiled["ready"] or "No PanelWindow backend loaded" in compiled["error"], compiled["error"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
