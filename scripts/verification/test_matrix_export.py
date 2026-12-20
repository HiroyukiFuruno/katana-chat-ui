"""UNITの小さいELF印付きbytesで保存境界を検査し、native成功とはしない。"""
import json
from pathlib import Path
import tempfile
import unittest

from scripts.verification.matrix_export import export, verify_saved
from scripts.verification.records import digest


class MatrixExportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.target = self.root/'target'
        self.target.mkdir()
        self.output = self.root/'saved'

    def binary(self, name='kcu-storybook', profile='release'):
        path = self.target/profile/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'\x7fELFUNIT '+name.encode())
        return path

    def test_smoke_binary_and_profiles_are_saved_and_read_back(self):
        binary = self.binary()
        profile = self.target/'UNIT.profraw'
        profile.write_bytes(b'UNIT raw profile; not measured coverage')
        export(self.target, self.output, 'storybook-smoke')
        record = verify_saved(self.output)
        self.assertFalse(record['partial'])
        self.assertEqual(record['binaries'][0]['sha256'], digest(binary))
        self.assertEqual(digest(self.output/'binaries/release/kcu-storybook'), digest(binary))
        self.assertEqual((self.output/'target-evidence/UNIT.profraw').read_bytes(), profile.read_bytes())
        self.assertTrue(binary.exists())

    def test_success_requires_all_mode_binaries_but_partial_preserves_available_output(self):
        self.binary()
        with self.assertRaises(ValueError):
            export(self.target, self.output, 'ime')
        partial = self.root/'partial'
        result = export(self.target, partial, 'ime', True)
        self.assertTrue(result['partial'])
        self.assertEqual(len(result['binaries']), 1)
        self.assertTrue(self.target.exists())

    def test_matrix_requires_three_hosts_and_storybook(self):
        for name in ('manual-host-egui', 'manual-host-floem', 'manual-host-gpui', 'kcu-storybook'):
            self.binary(name)
        result = export(self.target, self.output, 'matrix')
        self.assertEqual(len(result['binaries']), 4)

    def test_debug_hosts_do_not_satisfy_release_matrix(self):
        self.binary()
        for name in ('manual-host-egui', 'manual-host-floem', 'manual-host-gpui'):
            self.binary(name, 'debug')
        with self.assertRaisesRegex(ValueError, 'manual-host-egui.*manual-host-floem.*manual-host-gpui'):
            export(self.target, self.output, 'matrix')

    def test_cargo_build_directory_unit_is_preserved(self):
        binary = self.binary('build/katana-chat-ui/1234/out/katana_chat_ui-1234', 'debug')
        export(self.target, self.output, 'matrix', True)
        record = verify_saved(self.output)
        self.assertEqual(record['binaries'][0]['sha256'], digest(binary))

    def test_partial_run_saves_the_failed_core_unit_binary(self):
        binary = self.binary('deps/katana_chat_ui-1234', 'debug')
        result = export(self.target, self.output, 'matrix', True)
        self.assertEqual(len(result['binaries']), 1)
        self.assertEqual(digest(self.output/'unit-binaries/katana_chat_ui-1234'), digest(binary))

    def test_symlink_or_non_elf_binary_is_refused_without_changing_target(self):
        binary = self.binary()
        binary.write_bytes(b'not ELF')
        with self.assertRaises(ValueError):
            export(self.target, self.output, 'storybook-smoke')
        binary.unlink()
        external = self.root/'unrelated'
        external.write_bytes(b'\x7fELFUNIT unrelated')
        binary.symlink_to(external)
        with self.assertRaises(ValueError):
            export(self.target, self.root/'link-output', 'storybook-smoke')
        self.assertEqual(external.read_bytes(), b'\x7fELFUNIT unrelated')

    def test_saved_byte_changes_and_unknown_artifacts_are_refused(self):
        self.binary()
        export(self.target, self.output, 'storybook-smoke')
        saved = self.output/'binaries/release/kcu-storybook'
        saved.write_bytes(b'changed')
        with self.assertRaises(OSError):
            verify_saved(self.output)
        saved.write_bytes(self.target.joinpath('release/kcu-storybook').read_bytes())
        (self.output/'unknown').write_text('not in receipt')
        with self.assertRaises(ValueError):
            verify_saved(self.output)

    def test_traversal_duplicate_and_directory_symlink_receipts_are_refused(self):
        self.binary()
        export(self.target, self.output, 'storybook-smoke')
        path = self.output/'saved.json'
        rows = json.loads(path.read_text())
        for invalid in ([*rows, rows[0]], [{'path': '../outside', 'sha256': '0'*64}]):
            path.write_text(json.dumps(invalid))
            with self.assertRaises(ValueError):
                verify_saved(self.output)
        path.write_text(json.dumps(rows))
        (self.output/'linked-directory').symlink_to(self.target, target_is_directory=True)
        with self.assertRaises(ValueError):
            verify_saved(self.output)

    def test_output_cannot_overlap_target_or_follow_a_parent_symlink(self):
        self.binary()
        with self.assertRaises(ValueError):
            export(self.target, self.target/'saved', 'storybook-smoke')
        alias = self.root/'alias'
        alias.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            export(self.target, alias/'other', 'storybook-smoke')
