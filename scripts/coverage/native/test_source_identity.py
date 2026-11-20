"""Pure native source fixtures; no compiler, Docker, GUI or real profiles."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

MATRIX = Path(__file__).resolve().parents[1] / 'matrix'
sys.path.insert(0, str(MATRIX))
from artifacts import InvalidEvidence, artifact
from test_matrix import FixtureCase
import test_reviewed_anchor as anchor_fixtures

SPEC = importlib.util.spec_from_file_location('native_source_run', Path(__file__).with_name('run.py'))
RUN = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUN)


class NativeSourceTests(FixtureCase):
    def fixture(self):
        anchor = anchor_fixtures.AnchorTests.make_anchor(self)
        workspace = Path(anchor['workspace'])
        snapshot = json.loads(Path(anchor['source_snapshot']['path']).read_text())
        for name in RUN.LOCK_PATHS:
            record = self.file(str(workspace.relative_to(self.root) / name), 'UNIT lock')
            snapshot[name] = record['sha256']
        self.file("workspace/scripts/coverage/native/run.py", "UNIT native infra")
        self.seal(anchor, snapshot)
        return anchor, snapshot

    def seal(self, anchor, snapshot):
        path = Path(anchor['source_snapshot']['path'])
        path.write_text(json.dumps(snapshot))
        anchor['source_snapshot'] = artifact(path)
        anchor['expected']['source_count'] = len(snapshot)
        record = self.file('anchor.json', json.dumps(anchor))
        return RUN.parse_args(['out', '--source-snapshot', str(path),
                              '--source-snapshot-sha256', anchor['source_snapshot']['sha256'],
                              '--reviewed-anchor', record['path'], '--reviewed-anchor-sha256', record['sha256']])

    def identity(self, anchor, snapshot):
        options = self.seal(anchor, snapshot)
        with patch.object(RUN, 'ROOT', Path(anchor['workspace'])), patch.object(RUN, '__file__', str(Path(anchor['workspace']) / 'scripts/coverage/native/run.py')), patch.object(RUN.subprocess, 'check_output', return_value=b'UNIT HEAD'):
            return RUN.source_identity(options)

    def test_full_reviewed_anchor_and_all_seven_locks_pass(self):
        anchor, snapshot = self.fixture()
        result = self.identity(anchor, snapshot)
        self.assertEqual(set(result['locks']), RUN.LOCK_PATHS)
        self.assertEqual(result['files'], snapshot)

    def test_every_lock_omission_and_seven_lock_path_swap_rejected(self):
        anchor, snapshot = self.fixture()
        for name in RUN.LOCK_PATHS:
            with self.subTest(name=name):
                shortened = {key: value for key, value in snapshot.items() if key != name}
                with self.assertRaisesRegex(RuntimeError, 'all seven'):
                    self.identity(anchor, shortened)
                swapped = dict(shortened)
                record = self.file('workspace/replacement/Cargo.lock', 'UNIT lock')
                swapped['replacement/Cargo.lock'] = record['sha256']
                with self.assertRaisesRegex(RuntimeError, 'all seven'):
                    self.identity(anchor, swapped)

    def test_all_workspace_members_rust_omission_rejected(self):
        anchor, snapshot = self.fixture()
        for manifest in anchor['workspace_manifests']:
            extra = Path(manifest['path']).parent / 'omitted.rs'
            with self.subTest(member=manifest['path']):
                extra.write_text('fn omitted() {}')
                try:
                    with self.assertRaisesRegex(InvalidEvidence, 'source omitted/added'):
                        self.identity(anchor, snapshot)
                finally:
                    extra.rename(extra.with_suffix('.fixture-finished'))

    def test_external_snapshot_and_anchor_sha_mismatch_rejected(self):
        anchor, snapshot = self.fixture()
        for field in ('source_snapshot_sha256', 'reviewed_anchor_sha256'):
            options = self.seal(anchor, snapshot)
            setattr(options, field, '0' * 64)
            with self.subTest(field=field), patch.object(RUN, 'ROOT', Path(anchor['workspace'])):
                with self.assertRaises((InvalidEvidence, RuntimeError)):
                    RUN.source_identity(options)

    def test_changed_source_and_lock_bytes_rejected(self):
        anchor, snapshot = self.fixture()
        for relative in ('member-0/code.rs', *RUN.LOCK_PATHS):
            path = Path(anchor['workspace']) / relative
            original = path.read_bytes()
            with self.subTest(relative=relative):
                path.write_bytes(original + b' changed')
                try:
                    with self.assertRaisesRegex(InvalidEvidence, 'SHA mismatch'):
                        self.identity(anchor, snapshot)
                finally:
                    path.write_bytes(original)

    def test_fresh_reprobe_refuses_old_source_and_missing_anchor(self):
        anchor, snapshot = self.fixture()
        before = self.identity(anchor, snapshot)
        replay = self.root / 'replay'
        replay.mkdir()
        for field in ('files', 'locks', 'native_test_infra', 'source_snapshot', 'reviewed_anchor'):
            for filename in ('source-before.json', 'source-after.json'):
                for name in ('source-before.json', 'source-after.json'):
                    (replay / name).write_text(json.dumps(before))
                modified = dict(before)
                modified[field] = {}
                (replay / filename).write_text(json.dumps(modified))
                with self.subTest(field=field, filename=filename), self.assertRaisesRegex(RuntimeError, 'reprobe origin'):
                    RUN.validate_reprobe(replay, before)

    def test_extra_lock_and_escaping_snapshot_path_rejected(self):
        anchor, snapshot = self.fixture()
        record = self.file('workspace/extra/Cargo.lock', 'UNIT lock')
        for name in ('extra/Cargo.lock', '../escape.rs'):
            changed = dict(snapshot)
            changed[name] = record['sha256']
            with self.subTest(name=name), self.assertRaises((InvalidEvidence, RuntimeError)):
                self.identity(anchor, changed)

    def test_snapshot_bytes_and_duplicate_json_keys_rejected(self):
        anchor, snapshot = self.fixture()
        for contents in ('{}', '{"duplicate": "one", "duplicate": "two"}'):
            options = self.seal(anchor, snapshot)
            path = Path(options.source_snapshot)
            path.write_text(contents)
            if contents != '{}':
                anchor['source_snapshot'] = artifact(path)
                record = self.file('anchor.json', json.dumps(anchor))
                options.reviewed_anchor_sha256 = record['sha256']
                options.source_snapshot_sha256 = anchor['source_snapshot']['sha256']
            with self.subTest(contents=contents), patch.object(RUN, 'ROOT', Path(anchor['workspace'])):
                with self.assertRaises(InvalidEvidence):
                    RUN.source_identity(options)

    def test_review_evidence_and_metadata_member_omission_rejected(self):
        anchor, snapshot = self.fixture()
        metadata_path = Path(anchor['workspace_metadata']['path'])
        metadata = json.loads(metadata_path.read_text())
        metadata['workspace_members'].pop()
        metadata_path.write_text(json.dumps(metadata))
        anchor['workspace_metadata'] = artifact(metadata_path)
        with self.assertRaisesRegex(InvalidEvidence, 'incomplete no-deps'):
            self.identity(anchor, snapshot)
        Path(anchor['review_evidence']['path']).write_text('')
        with self.assertRaisesRegex(InvalidEvidence, 'SHA mismatch'):
            self.identity(anchor, snapshot)

    def test_legacy_cli_and_complete_fresh_cli_are_preserved(self):
        args = RUN.parse_args(['out', '--reprobe-from', 'origin'])
        self.assertEqual(args.reprobe_from, 'origin')
        anchor, snapshot = self.fixture()
        self.assertEqual(self.seal(anchor, snapshot).out, 'out')

    def test_all_partial_fresh_argument_sets_rejected(self):
        flags = ('--source-snapshot', '--source-snapshot-sha256', '--reviewed-anchor', '--reviewed-anchor-sha256')
        for mask in range(1, (1 << len(flags)) - 1):
            argv = ['out']
            for bit, flag in enumerate(flags):
                if mask & (1 << bit):
                    argv.extend((flag, 'value'))
            with self.subTest(mask=mask), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                RUN.parse_args(argv)


if __name__ == '__main__':
    unittest.main()
