"""Pure inventory/parser/byte preservation tests; never execute Cargo or LLVM."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from capture import environment

from common import artifact, command, save_json, successful
from common import InvalidEvidence
from capture_bundle import export_argv, inputs, preserve


class CaptureTests(unittest.TestCase):
    def test_failed_measurement_preserves_exit_and_only_reports_bounded_diagnostics(self):
        program = (
            "import sys; print('test ui::layout ... FAILED'); "
            "print('test bad/value ... FAILED'); print('::error::private data'); "
            "print('error: No space left on device /private/path',file=sys.stderr); sys.exit(101)"
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            record = command(root, root, 'trace0', [sys.executable, '-c', program])
            self.assertEqual(record['exit'], 101)
            with self.assertRaises(InvalidEvidence) as caught:
                successful(record)
            self.assertEqual(str(caught.exception),
                             'command failed: stage=trace0 exit=101 errors=disk-full tests=ui::layout')
            self.assertIn('private data', (root/'trace0.stdout').read_text())
            self.assertTrue((root/'trace0.command.json').is_file())

    def test_diagnostics_do_not_change_success_or_llvm_warning_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            program = "import sys; print('warning', file=sys.stderr)"
            record = command(root, root, 'llvm_cov', [sys.executable, '-c', program])
            successful(record)
            with self.assertRaisesRegex(InvalidEvidence, 'LLVM diagnostic'):
                successful(record, diagnostics=True)
            with self.assertRaisesRegex(InvalidEvidence, '^command failed$'):
                successful(dict(record, exit=False))

    def test_failed_command_does_not_expose_unknown_names_or_changed_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            argv = [sys.executable, '-c', 'raise SystemExit(3)']
            record = command(root, root, 'private', argv)
            with self.assertRaisesRegex(InvalidEvidence, '^command failed: stage=unknown exit=3$'):
                successful(record)
            record = command(root, root, 'json', argv)
            (root/'json.stdout').write_text('test replaced::test ... FAILED')
            with self.assertRaisesRegex(InvalidEvidence, 'exit=3 diagnostics=unavailable$'):
                successful(record)

    def test_only_the_last_part_and_five_test_names_are_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            program = ("print('test ignored ... FAILED'); print('x'*270000); "
                       "[print(f'test t{i} ... FAILED') for i in range(10)]; raise SystemExit(1)")
            record = command(root, root, 'trace1', [sys.executable, '-c', program])
            with self.assertRaisesRegex(InvalidEvidence, 'exit=1 tests=t0,t1,t2,t3,t4$'):
                successful(record)

    def test_build_budget_reserves_host_capacity_and_respects_lower_limits(self):
        for cores, limit, expected in [(12, {}, '6'), (4, {}, '3'), (1, {}, '1'),
                                       (None, {}, '1'), (12, {'CARGO_BUILD_JOBS': '2'}, '2')]:
            with patch('capture.os.cpu_count', return_value=cores), patch.dict('os.environ', limit, clear=True):
                self.assertEqual(environment(Path('target'))['CARGO_BUILD_JOBS'], expected)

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
