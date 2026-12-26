import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).parent
HELPER = ROOT / "lifecycle.sh"


class LifecycleLogTests(unittest.TestCase):
    def run_helper(self, script: str, directory: Path) -> subprocess.CompletedProcess[str]:
        environment = os.environ.copy()
        environment["IME_LIFECYCLE_DIR"] = str(directory)
        return subprocess.run(
            ["bash", "-c", f"source {HELPER}; ime_lifecycle_init; {script}"],
            env=environment,
            text=True,
            capture_output=True,
            check=False,
        )

    def test_failed_stage_keeps_exit_and_records_first_anomaly_and_stderr(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.run_helper(
                "ime_lifecycle_run failing-stage bash -c 'echo private-error >&2; exit 23'",
                Path(directory),
            )
            lifecycle = Path(directory)
            self.assertEqual(result.returncode, 23)
            self.assertIn("stage=failing-stage end exit=23", (lifecycle / "events.log").read_text())
            self.assertEqual((lifecycle / "first-anomaly.log").read_text().count("exit=23"), 1)
            self.assertEqual((lifecycle / "failing-stage.stderr").read_text(), "private-error\n")

    def test_first_anomaly_is_not_replaced_by_later_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.run_helper(
                "ime_lifecycle_run first false || true; ime_lifecycle_run second bash -c 'exit 7'",
                Path(directory),
            )
            self.assertEqual(result.returncode, 7)
            anomaly = (Path(directory) / "first-anomaly.log").read_text()
            self.assertIn("stage=first exit=1", anomaly)
            self.assertNotIn("stage=second", anomaly)


if __name__ == "__main__":
    unittest.main()
