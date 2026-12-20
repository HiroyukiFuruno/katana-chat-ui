"""UNIT regression for the real focus manifest producer and source closure."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from artifacts import InvalidEvidence
from native.focus_stage import prepare_focus
from native_roles import FOCUS_BINARY, focus_paths
from unit_canonical_fixture import UnitFixture


HELPERS = ("driver", "support", "observations", "display", "boot", "wrapper", "verify")


class FocusManifestProducerTests(unittest.TestCase):
    def fixture(self, modern=False, mutate_observations=False):
        root = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, root)
        fixture = UnitFixture(root, False)
        out = fixture.origin / "native"
        binary = out / "focus-binary/native_focus_contract"
        binary.parent.mkdir()
        shutil.copyfile(out / "objects/native_focus_contract", binary)
        for name in ("snapshot-receipt.json", "focus-execution-manifest.json", "focus-source.json"):
            (out / name).unlink()
        code_root = None
        if modern:
            code_root = root / "executing-code"
            shutil.copytree(fixture.workspace / "scripts", code_root / "scripts")
            if mutate_observations:
                (code_root / "scripts/coverage/native/focus/observations.py").write_text("changed\n")
            (out / "code-origin.json").write_text("{}\n")
        before = json.loads((out / "source-before.json").read_text())
        return fixture, out, before, code_root

    @staticmethod
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def assert_manifest(self, fixture, out, before, code_root):
        prepare_focus(out, before, "sha256:" + "2" * 64, fixture.workspace,
                      code_root=code_root, io=fixture.io)
        manifest = json.loads((out / "focus-execution-manifest.json").read_text())
        self.assertEqual(set(manifest["files"]), set(focus_paths()))
        expected_root = "/tools" if code_root else "/workspace"
        for role in HELPERS:
            relative = "scripts/coverage/native/focus/" + Path(focus_paths()[role]).name
            subject = fixture.workspace / relative
            executing = (code_root or fixture.workspace) / relative
            self.assertEqual(before["files"][relative], self.digest(subject))
            self.assertEqual(self.digest(executing), before["files"][relative])
            self.assertEqual(manifest["files"][role]["sha256"], self.digest(executing))
            self.assertEqual(manifest["files"][role]["container_path"], expected_root + "/" + relative)
        self.assertEqual(manifest["files"]["observations"]["sha256"],
                         before["files"]["scripts/coverage/native/focus/observations.py"])
        self.assertEqual(manifest["files"]["binary"]["container_path"], FOCUS_BINARY)

    def test_default_and_code_root_producers_emit_all_thirteen_roles_and_closures(self):
        for modern in (False, True):
            with self.subTest(code_root=modern):
                self.assert_manifest(*self.fixture(modern))

    def test_changed_executing_observations_is_rejected(self):
        fixture, out, before, code_root = self.fixture(True, True)
        with self.assertRaises(InvalidEvidence):
            prepare_focus(out, before, "sha256:" + "2" * 64, fixture.workspace,
                          code_root=code_root, io=fixture.io)
