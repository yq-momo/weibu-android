"""Only an identified UiAutomation read failure is eligible for one more observation."""
import subprocess
import unittest
from unittest.mock import Mock

from android_smoke import Emulator

CRASH = """E AndroidRuntime: FATAL EXCEPTION: UiAutomation
E AndroidRuntime: PID: 3309
E AndroidRuntime: java.lang.RuntimeException: Bad file descriptor"""
NODE = (b'<hierarchy><node package="com.weibu.local.preview" class="android.widget.Button" '
        b'text="Save" enabled="true" bounds="[20,20][80,60]"/></hierarchy>')
DUMP = "UI hierchary dumped to: /sdcard/weibu-quality.xml"


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.device = Emulator.__new__(Emulator)
        self.device.package = "com.weibu.local.preview"
        self.device.pid = "3228"
        self.device.actions = []
        self.device.observations = []
        self.device.adb = Mock(return_value=NODE)

    def dump_failure(self, code=137, output=b"3309\n"):
        return subprocess.CalledProcessError(code, "uiautomator", output=output)

    def test_known_observer_failure_can_read_again_without_replaying_tap(self):
        self.device.shell = Mock(side_effect=[self.dump_failure(), CRASH, "3228",
                                              "3310\n" + DUMP, ""])
        self.device.expect("Save", tap=True)
        calls = [c.args for c in self.device.shell.call_args_list]
        self.assertTrue(calls[0][0].startswith("echo $$ && exec uiautomator dump "))
        self.assertIn("--pid=3309", calls[1])
        self.assertEqual(calls[2], ("pidof", self.device.package))
        self.assertEqual(calls[0], calls[3])
        self.assertEqual(calls[4:], [("input", "tap", 50, 40)])
        self.assertEqual(len(self.device.observations), 1)
        self.assertEqual(self.device.actions, ["tap Save"])

    def test_other_exits_missing_identity_app_death_and_repeated_failure_must_stop(self):
        for responses in [
            [self.dump_failure(1)], [self.dump_failure(output=b"")],
            [self.dump_failure(), CRASH.replace("UiAutomation", "main")],
            [self.dump_failure(), CRASH.replace("Bad file descriptor", "other error")],
            [self.dump_failure(), CRASH, "4000"],
            [self.dump_failure(), CRASH, "3228", self.dump_failure()],
        ]:
            with self.subTest(responses=responses):
                self.device.shell = Mock(side_effect=responses)
                with self.assertRaises(subprocess.CalledProcessError):
                    self.device.expect("Save", tap=True)
                self.device.adb.assert_not_called()
                self.assertFalse(self.device.actions)

    def test_an_incomplete_read_never_uses_an_old_control_tree(self):
        self.device.shell = Mock(side_effect=[
            "ERROR: controls could not be dumped", DUMP
        ])
        self.device.expect("Save")
        self.assertEqual(self.device.shell.call_count, 2)
        self.device.adb.assert_called_once()
        self.assertEqual(len(self.device.observations), 1)

    def test_hidden_edit_button_is_scrolled_into_view_before_the_single_tap(self):
        self.device.device = {"pixels": [640, 1280]}
        hidden = NODE.replace(b"[20,20][80,60]", b"[0,0][0,0]")
        self.device.adb.side_effect = [hidden, NODE]
        self.device.shell = Mock(side_effect=[DUMP, "", DUMP, ""])
        self.device.expect("Save", kind="Button", reveal=True, tap=True)
        controls = [c.args for c in self.device.shell.call_args_list if c.args[0] == "input"]
        self.assertEqual([action[1] for action in controls], ["swipe", "tap"])
        self.assertEqual(controls[-1][2:], (50, 40))

    def test_input_failures_are_never_retried(self):
        self.device.shell = Mock(side_effect=[DUMP, self.dump_failure()])
        with self.assertRaises(subprocess.CalledProcessError):
            self.device.expect("Save", tap=True)
        self.assertEqual(self.device.shell.call_count, 2)
        self.assertFalse(self.device.observations)
        self.assertFalse(self.device.actions)


if __name__ == "__main__":
    unittest.main()
