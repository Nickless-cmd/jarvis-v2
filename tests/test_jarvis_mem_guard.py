"""Safety gates for the host API memory guard."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from infra.ct105 import jarvis_mem_guard as guard


class MemoryGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.patches = [
            patch.object(guard, "STATE_FILE", root / "pressure.json"),
            patch.object(guard, "LOG_FILE", root / "guard.log"),
            patch.object(guard, "IDLE_MARGIN_SECONDS", 0),
            patch.object(guard.time, "sleep"),
            patch.object(guard.time, "time", return_value=1000),
            patch.object(guard, "_unit_value", side_effect=lambda key: {
                "ControlGroup": "/system.slice/jarvis-api.service",
                "ExecMainPID": "123",
            }[key]),
            patch.object(guard, "_anon_bytes", return_value=guard.ANON_THRESHOLD + 1),
            patch.object(guard, "_idle_state", return_value="idle"),
            patch.object(guard, "_run", return_value=subprocess.CompletedProcess([], 0, "", "")),
        ]
        self.mocks = [p.start() for p in self.patches]
        for p in self.patches:
            self.addCleanup(p.stop)
        self.restart = self.mocks[-1]

    def sustained(self):
        guard.STATE_FILE.write_text(json.dumps({"pid": "123", "first_seen": 900}))

    def assert_no_restart(self):
        self.assertFalse(any(call.args[:2] == ("systemctl", "restart")
                             for call in self.restart.call_args_list))

    def test_first_high_sample_only_records_pressure(self):
        self.assertEqual(guard.main(), 0)
        self.assertEqual(guard._state(), {"pid": "123", "first_seen": 1000})
        self.assert_no_restart()

    def test_busy_or_unknown_defers_restart(self):
        for state in ("busy", "unknown"):
            with self.subTest(state=state):
                self.sustained()
                self.restart.reset_mock()
                with patch.object(guard, "_idle_state", return_value=state):
                    self.assertEqual(guard.main(), 0)
                self.assert_no_restart()

    def test_new_turn_during_margin_cancels_restart(self):
        self.sustained()
        with patch.object(guard, "_idle_state", side_effect=["idle", "busy"]):
            self.assertEqual(guard.main(), 0)
        self.assert_no_restart()

    def test_recovered_memory_cancels_restart(self):
        self.sustained()
        with patch.object(guard, "_anon_bytes", side_effect=[guard.ANON_THRESHOLD + 1, 0]):
            self.assertEqual(guard.main(), 0)
        self.assert_no_restart()
        self.assertFalse(guard.STATE_FILE.exists())

    def test_corrupt_state_starts_new_pressure_window(self):
        guard.STATE_FILE.write_text('{"pid":"123","first_seen":"bad"}')
        self.assertEqual(guard.main(), 0)
        self.assertEqual(guard._state(), {"pid": "123", "first_seen": 1000})
        self.assert_no_restart()

    def test_sustained_idle_restarts_once(self):
        self.sustained()
        self.assertEqual(guard.main(), 0)
        self.assertEqual(self.restart.call_args_list[0].args,
                         ("systemctl", "restart", guard.SERVICE))
        self.assertFalse(guard.STATE_FILE.exists())

    def test_dry_run_never_restarts(self):
        self.sustained()
        self.assertEqual(guard.main(dry_run=True), 0)
        self.assert_no_restart()
        self.assertTrue(guard.STATE_FILE.exists())


if __name__ == "__main__":
    unittest.main()
