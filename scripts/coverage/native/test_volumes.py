"""Docker API unit boundaries; these fixtures are not real native acceptance."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from .volumes import OWNER, owned_volumes


class Engine:
    def __init__(self):
        self.volumes = {}
        self.calls = []
        self.busy = False
        self.collision = False

    def run(self, arguments):
        self.calls.append(arguments)
        if arguments[:2] == ['volume', 'ls']:
            return '\n'.join(self.volumes)
        if arguments[:2] == ['volume', 'create']:
            name = arguments[-1]
            owner = arguments[-2].split('=', 1)[1]
            self.volumes.setdefault(name, 'foreign' if self.collision else owner)
            return name
        if arguments[:2] == ['volume', 'inspect']:
            name = arguments[-1]
            return json.dumps([{'Name': name, 'Labels': {OWNER: self.volumes[name]}}])
        if arguments[:2] == ['ps', '-aq']:
            return 'referencing-container' if self.busy else ''
        if arguments[:2] == ['volume', 'rm']:
            del self.volumes[arguments[-1]]
            return arguments[-1]
        raise AssertionError('unexpected Docker operation: ' + repr(arguments))


class NativeVolumeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.output = Path(temporary.name).resolve()
        self.engine = Engine()
        patcher = patch('scripts.coverage.native.volumes.docker', side_effect=self.engine.run)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.paths = {'cohort': '123-1', 'target_volume': 'kcu-native4-123-1-target',
                      'cargo_volume': 'kcu-native4-123-1-cargo'}
        self.recovered = []

    def recover(self):
        self.recovered.append(True)
        (self.output / 'partial.profraw').write_bytes(b'partial-profile')

    def receipt(self):
        return json.loads((self.output / 'native-volume-result.json').read_text())

    def test_success_saves_evidence_and_removes_exact_owned_volumes(self):
        with owned_volumes(self.paths, self.output, self.recover):
            (self.output / 'real-stage-log.txt').write_text('UNIT stage output')
        self.assertEqual(self.engine.volumes, {})
        self.assertEqual(self.recovered, [])
        self.assertEqual(self.receipt()['removed'], [self.paths['target_volume'], self.paths['cargo_volume']])
        self.assertEqual(self.receipt()['state'], 'finished')
        rows = json.loads((self.output / 'native-artifacts-saved.json').read_text())
        self.assertEqual([row['path'] for row in rows], ['real-stage-log.txt'])
        self.assertFalse(any('--force' in call or '-f' in call for call in self.engine.calls))

    def test_failed_stage_recovers_partial_output_before_removal(self):
        with self.assertRaisesRegex(ValueError, 'stage failed'):
            with owned_volumes(self.paths, self.output, self.recover):
                raise ValueError('stage failed')
        self.assertEqual(self.recovered, [True])
        self.assertEqual(self.engine.volumes, {})
        self.assertEqual((self.output / 'partial.profraw').read_bytes(), b'partial-profile')
        self.assertEqual(self.receipt()['state'], 'failed-finalized')

    def test_existing_or_racing_foreign_volume_is_never_removed(self):
        self.engine.collision = True
        with self.assertRaisesRegex(RuntimeError, 'ownership differs'):
            with owned_volumes(self.paths, self.output, self.recover):
                self.fail('foreign volume must not be used')
        self.assertEqual(self.engine.volumes[self.paths['target_volume']], 'foreign')
        self.assertFalse(any(call[:2] == ['volume', 'rm'] for call in self.engine.calls))

    def test_container_reference_retains_volumes_without_recovery_read(self):
        with self.assertRaisesRegex(RuntimeError, 'container reference'):
            with owned_volumes(self.paths, self.output, self.recover):
                self.engine.busy = True
        self.assertEqual(len(self.engine.volumes), 2)
        self.assertEqual(self.recovered, [])
        self.assertEqual(self.receipt()['state'], 'retained')

    def test_evidence_save_failure_retains_owned_volumes(self):
        with patch('scripts.coverage.native.volumes.persist_tree', side_effect=OSError('save failed')):
            with self.assertRaisesRegex(OSError, 'save failed'):
                with owned_volumes(self.paths, self.output, self.recover):
                    pass
        self.assertEqual(len(self.engine.volumes), 2)
        self.assertEqual(self.receipt()['state'], 'retained')

    def test_recovery_failure_preserves_primary_error_and_resources(self):
        def failed_recovery():
            raise OSError('cannot save partial output')
        with self.assertRaisesRegex(ValueError, 'primary failure') as caught:
            with owned_volumes(self.paths, self.output, failed_recovery):
                raise ValueError('primary failure')
        self.assertIn('cannot save partial output', ' '.join(caught.exception.__notes__))
        self.assertEqual(len(self.engine.volumes), 2)
        self.assertEqual(self.receipt()['state'], 'retained')
