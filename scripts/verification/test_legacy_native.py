import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from scripts.verification import legacy_native
from scripts.verification.records import digest, save_json


class FakeDocker:
    def __init__(self, preview, export, remove, receipt=True, image=None, tamper=False, partial_value=True):
        self.preview = preview
        self.export = export
        self.remove = remove
        self.receipt = receipt
        self.image = image or completed(0, stdout="sha256:" + "a" * 64)
        self.tamper = tamper
        self.partial_value = partial_value
        self.commands = []

    def __call__(self, command, **kwargs):
        self.commands.append(command)
        if command == [str(legacy_native.sys.executable), str(legacy_native.CACHE)]:
            return self.preview
        if command[:3] == ["docker", "image", "inspect"]:
            return self.image
        if any("matrix_export.py" in str(item) for item in command):
            output = self.output
            if self.receipt:
                output.mkdir(parents=True, exist_ok=True)
                save_json(output / "export.json", {"schema": "kcu-native-target-export-v1", "mode": "ime", "partial": self.partial_value})
                save_json(output / "saved.json", [{"path": "export.json", "sha256": digest(output / "export.json")}])
                if self.tamper:
                    (output / "export.json").write_text("tampered\n", encoding="utf-8")
            return self.export
        return self.remove


def completed(code=0, error="", stdout=""):
    return subprocess.CompletedProcess([], code, stdout, error)


def preview(state="present", eligible=True):
    return completed(0, stdout=json.dumps({"volumes": [{"name": legacy_native.TARGET, "state": state, "eligible_for_removal": eligible}]}))


class LegacyNativeLifecycleTests(unittest.TestCase):
    def run_case(self, docker, expected, receipt=True):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            output = root / "native-target" / "ime"
            cleanup = root / "cleanup.json"
            docker.output = output
            actual = legacy_native.run_lifecycle("kcu-v010-linux-target", output, cleanup, True, docker)
            record = json.loads(cleanup.read_text(encoding="utf-8"))
            self.assertEqual(expected, actual)
            return record

    def test_success_exports_then_removes_exact_target(self):
        docker = FakeDocker(preview(), completed(), completed())
        record = self.run_case(docker, 0)
        self.assertEqual("saved_and_verified", record["export"])
        self.assertEqual("removed", record["cleanup"])

    def test_build_failure_preserves_target(self):
        record = self.run_case(FakeDocker(preview(), completed(17), completed()), 1)
        self.assertEqual("preserved_export_failure", record["cleanup"])

    def test_reference_refusal_preserves_target(self):
        record = self.run_case(FakeDocker(preview(eligible=False), completed(), completed()), 1)
        self.assertEqual("preserved_preview_rejection", record["cleanup"])

    def test_save_failure_preserves_target(self):
        docker = FakeDocker(preview(), completed(), completed(), receipt=False)
        record = self.run_case(docker, 1)
        self.assertEqual("preserved_save_failure", record["cleanup"])

    def test_saved_content_tampering_preserves_target(self):
        docker = FakeDocker(preview(), completed(), completed(), tamper=True)
        record = self.run_case(docker, 1)
        self.assertEqual("preserved_save_failure", record["cleanup"])

    def test_partial_receipt_requires_boolean_identity(self):
        for value in (0, 1, "true"):
            with self.subTest(value=value):
                docker = FakeDocker(preview(), completed(), completed(), partial_value=value)
                record = self.run_case(docker, 1)
                self.assertEqual("preserved_save_failure", record["cleanup"])

    def test_invalid_image_identity_preserves_target(self):
        docker = FakeDocker(preview(), completed(), completed(), image=completed(0, stdout="sha256:short"))
        record = self.run_case(docker, 1)
        self.assertEqual("preserved_image_identity_failure", record["cleanup"])

    def test_resolved_image_id_is_used_for_export(self):
        docker = FakeDocker(preview(), completed(), completed())
        self.run_case(docker, 0)
        export_command = next(command for command in docker.commands if any("matrix_export.py" in str(item) for item in command))
        self.assertIn("sha256:" + "a" * 64, export_command)

    def test_reference_rejection_does_not_export(self):
        docker = FakeDocker(preview(eligible=False), completed(), completed())
        self.run_case(docker, 1)
        self.assertFalse(any("matrix_export.py" in str(item) for command in docker.commands for item in command))

    def test_foreign_target_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "native-target" / "ime"
            with self.assertRaises(ValueError):
                legacy_native.run_lifecycle("foreign-target", output, Path(directory) / "cleanup.json", True, FakeDocker(preview(), completed(), completed()))

    def test_direct_action_script_help_has_no_import_error(self):
        script = Path(__file__).with_name("legacy_native.py")
        result = subprocess.run(["python3", "-B", str(script), "--help"], capture_output=True, text=True, check=False, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(0, result.returncode)
        self.assertNotIn("ModuleNotFoundError", result.stderr)

    def test_absent_target_is_successful_noop(self):
        record = self.run_case(FakeDocker(preview("absent", False), completed(), completed()), 0)
        self.assertEqual("no-op", record["cleanup"])


if __name__ == "__main__":
    unittest.main()
