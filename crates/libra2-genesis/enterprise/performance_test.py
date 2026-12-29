"""Recovery must never turn a failed deployment into a successful observation."""

import tempfile
import unittest
from unittest import mock
from pathlib import Path
import performance as trial


class TestResume(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "trials").mkdir()
        (root / "world").mkdir()
        patches = mock.patch.multiple(
            trial, R=root, DATA=root / "trials", REG=root / "schedule.json"
        )
        patches.start()
        self.addCleanup(patches.stop)
        trial.put(trial.REG, {"schedule": [[0, "legacy"]], "worlds": 1})

    def interrupt(self, attempt, signed, retryable=True):
        trial.put(
            trial.DATA / f"0-legacy.{attempt}.interruption",
            dict(signed=signed, folder="world", retryable=retryable),
        )

    def test_signed_timeout_never_creates_a_second_cell(self):
        self.interrupt(0, True)
        with mock.patch.object(trial.campaign, "Cell") as cell:
            with self.assertRaisesRegex(AssertionError, "insufficient complete"):
                trial.run()
            cell.assert_not_called()
        self.assertFalse((trial.R / "performance.json").exists())

    def test_retry_budget_survives_restart(self):
        self.assertEqual(trial.attempts(0, "legacy"), 0)
        self.interrupt(0, False)
        self.assertEqual(trial.attempts(0, "legacy"), 1)
        self.interrupt(1, False)
        self.assertIsNone(trial.attempts(0, "legacy"))

    def test_non_transport_fault_is_terminal(self):
        self.interrupt(0, False, False)
        self.assertIsNone(trial.attempts(0, "legacy"))

    def test_missing_data_does_not_count_as_a_failure_record(self):
        with self.assertRaisesRegex(AssertionError, "trial has not finished"):
            trial.analyze()


if __name__ == "__main__":
    unittest.main()
