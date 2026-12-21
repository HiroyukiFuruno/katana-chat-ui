"""UNITで一次終了値・後続export・再試行拒否を検査する。Dockerは起動しない。"""
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts.verification import matrix_run as matrix

IMAGE = 'sha256:' + '1'*64


class MatrixRunTests(unittest.TestCase):
    def test_runner_owns_each_fresh_case_and_export(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            matrix.prepare_image_directories(root)
            cases = list(root.glob('*/*'))
            self.assertEqual(len(cases), 15)
            self.assertTrue(all(case.is_dir() and case.owner() == root.owner() for case in cases))
            with self.assertRaises(FileExistsError):
                matrix.prepare_image_directories(root)
            with patch.object(matrix.sys, 'platform', 'linux'):
                argv = matrix.export_argv(root, IMAGE, {'cohort': '1', 'target_volume': 'test'}, 'matrix', False)
            self.assertEqual(argv[argv.index('--user') + 1], f'{matrix.os.getuid()}:{matrix.os.getgid()}')

    def exercise(self, matrix_exit=0, export_exit=0, image_exit=0,
                 after_error=False, changed=False, signal=False, archive=None):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        output = root/'output'
        output.mkdir()
        calls, owned, recoveries = [], [], []

        def phase(argv, cwd, env, log):
            calls.append(argv)
            if argv[:3] == ['docker', 'image', 'inspect']:
                log.write_text(json.dumps([{'Id': IMAGE, 'Os': 'linux', 'Architecture': 'arm64'}]))
            else:
                log.write_text('UNIT only; not native evidence\n')
            is_export = 'python3' in argv
            is_matrix = 'scripts/screenshot/linux/run-checks.sh' in argv
            if is_matrix and signal:
                raise SystemExit(143)
            code = export_exit if is_export else matrix_exit if is_matrix else image_exit if argv[1] == 'build' else 0
            return {'argv': argv, 'exit': code, 'descendants_active': False, 'signals': []}

        @contextmanager
        def volumes(paths, lifecycle, recover):
            owned.append(paths)
            try:
                yield
            except BaseException as primary:
                recoveries.append(True)
                try:
                    recover()
                except BaseException as error:
                    primary.add_note(str(error))
                raise

        identities = [{'head': 'UNIT'}, {'head': 'UNIT'}]
        if after_error:
            identities[1] = subprocess.CalledProcessError(1, ['git', 'rev-parse', 'HEAD'])
        snapshots = [{'code': 'before'}, {'code': 'after' if changed else 'before'}]
        with patch.object(matrix, 'ROOT', root), patch.object(matrix, 'source_identity', side_effect=identities), \
             patch.object(matrix.matrix_cache, 'archive', return_value=archive), \
             patch.object(matrix, 'snapshot', side_effect=snapshots), patch.object(matrix, 'capacity'), \
             patch.object(matrix, 'run_phase', side_effect=phase), patch.object(matrix, 'owned_volumes', side_effect=volumes), \
             patch.object(matrix, 'persist_tree'), patch.object(matrix, 'verify_saved', return_value={
                 'mode': 'matrix', 'partial': bool(matrix_exit or signal)}):
            code = matrix.execute('matrix', output)
        receipt = json.loads(next(output.glob('lifecycle-*/run.json')).read_text())
        return code, calls, owned, recoveries, receipt

    def test_trusted_cache_fetches_before_offline_build_and_never_during_export(self):
        code, calls, _, _, _ = self.exercise(archive=Path('/archive.tar.gz'))
        self.assertEqual(code, 0)
        fetch, build, export = calls[-3:]
        self.assertIn('scripts/coverage/native/fetch.sh', fetch)
        self.assertNotIn(matrix.matrix_cache.VOLUME, str(fetch))
        self.assertIn(matrix.matrix_cache.VOLUME, str(build))
        self.assertIn('CARGO_NET_OFFLINE=true', build)
        self.assertNotIn(matrix.matrix_cache.VOLUME, str(export))

    def test_success_uses_resolved_image_fresh_volume_and_original_matrix_command(self):
        code, calls, owned, _, receipt = self.exercise()
        self.assertEqual(code, 0)
        self.assertEqual(len(owned), 1)
        command = next(c for c in calls if 'scripts/screenshot/linux/run-checks.sh' in c)
        self.assertIn(IMAGE, command)
        self.assertNotIn(matrix.IMAGE, command)
        self.assertEqual(command[-2:], ['scripts/screenshot/linux/run-checks.sh', 'matrix'])
        self.assertTrue(owned[0]['target_volume'].startswith('kcu-native4-'))
        self.assertNotIn('kcu-v010-linux-target', ' '.join(command))
        self.assertTrue(receipt['source_unchanged'])

    def test_failed_matrix_exports_partial_and_keeps_its_original_exit(self):
        code, calls, _, recoveries, _ = self.exercise(matrix_exit=17)
        self.assertEqual(code, 17)
        self.assertEqual(recoveries, [True])
        exported = [c for c in calls if 'python3' in c]
        self.assertEqual(len(exported), 1)
        self.assertIn('--partial', exported[0])

    def test_export_failure_is_not_retried_or_replaced_by_recovery_failure(self):
        code, calls, _, _, receipt = self.exercise(export_exit=5)
        self.assertEqual(code, 5)
        self.assertEqual(len([c for c in calls if 'python3' in c]), 1)
        self.assertIn('retaining original failure evidence', str(receipt['error']))

    def test_image_build_failure_creates_no_owned_volume(self):
        code, _, owned, _, _ = self.exercise(image_exit=23)
        self.assertEqual(code, 23)
        self.assertEqual(owned, [])

    def test_source_change_refuses_success(self):
        code, _, _, _, receipt = self.exercise(changed=True)
        self.assertEqual(code, 2)
        self.assertFalse(receipt['source_unchanged'])

    def test_source_after_failure_keeps_original_matrix_failure(self):
        code, _, _, _, receipt = self.exercise(matrix_exit=17, after_error=True)
        self.assertEqual(code, 17)
        self.assertFalse(receipt['source_unchanged'])
        self.assertIn('source_after_error', receipt)

    def test_signal_runs_partial_recovery_and_preserves_143(self):
        code, calls, _, recoveries, _ = self.exercise(signal=True)
        self.assertEqual(code, 143)
        self.assertEqual(recoveries, [True])
        self.assertIn('--partial', next(c for c in calls if 'python3' in c))
