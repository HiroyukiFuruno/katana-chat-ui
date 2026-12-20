"""Pure inventory/parser/byte preservation tests; never execute Cargo or LLVM."""
from pathlib import Path
import tempfile
import unittest

from common import artifact, save_json
from common import InvalidEvidence
from capture_bundle import export_argv, inputs, preserve


class CaptureTests(unittest.TestCase):
    def test_capture_is_independent_and_never_overwrites_previous_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / "input.profraw"
            source.write_bytes(b"measured")
            destination = root / "saved"
            records = preserve([source], root, destination)
            saved = Path(records[0]["saved"])
            self.assertFalse(saved.samefile(source))
            source.write_bytes(b"next run")
            self.assertEqual(saved.read_bytes(), b"measured")
            with self.assertRaises(FileExistsError):
                preserve([source], root, destination)
            self.assertEqual(saved.read_bytes(), b"measured")

    def test_actual_argv_parser_keeps_original_objects_profile_and_ignore(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            so, se = root / "out", root / "err"
            so.write_text("")
            text = "Running `/tool/llvm-cov export -format=text -instr-profile=/repo/target/p.profdata -object target/a -ignore-filename-regex TEST_POLICY`\n"
            se.write_text(text)
            record = {"stdout": artifact(so), "stderr": artifact(se)}
            argv = export_argv(record)
            self.assertEqual(argv[-2:], ["-ignore-filename-regex", "TEST_POLICY"])
            self.assertIn("-object", argv)
            se.write_text(text + text)
            record["stderr"] = artifact(se)
            with self.assertRaises(InvalidEvidence):
                export_argv(record)

    def test_fresh_profile_closure_and_saved_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            target = root / "target"
            target.mkdir()
            binary, raw, indexed = [target / n for n in ("binary", "one.profraw", "p.profdata")]
            for path in (binary, raw, indexed):
                path.write_bytes(path.name.encode())
            indexed.with_name("p-profraw-list").write_text(str(raw) + "\n")
            argv = ["/tool/llvm-cov", "export", "-format=text", "-instr-profile=" + str(indexed),
                    "-object", str(binary), "-ignore-filename-regex", "same-policy"]
            objects, profiles, merged = inputs(argv, root, target)
            saved = root / "saved"
            saved.mkdir()
            records = preserve(objects + profiles + [merged], root, saved)
            for record in records:
                self.assertEqual(Path(record["original"]).read_bytes(), Path(record["saved"]).read_bytes())
            extra = target / "unknown.profraw"
            extra.write_bytes(b"not declared")
            with self.assertRaises(InvalidEvidence):
                inputs(argv, root, target)


if __name__ == "__main__":
    unittest.main()
