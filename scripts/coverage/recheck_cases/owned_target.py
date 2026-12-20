from ._recheck_test_support import (
    AdmissionTestSupport, Path, mock, os,
    prepare_targets, tempfile,
)


class OwnedTargetTests(AdmissionTestSupport):
    def test_capture_parent_and_fresh_leaf_are_owned_before_compiler_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            cases = {
                'default': (None, 'target'),
                'relative': ('cache/../selected-target', 'selected-target'),
                'absolute': (None, 'absolute-target'),
            }
            for name, (configured, expected_name) in cases.items():
                with self.subTest(name=name):
                    source, output, environment = self.target_fixture(directory, name)
                    if name == 'absolute':
                        configured = str(source / expected_name)
                    if configured is not None:
                        environment['CARGO_TARGET_DIR'] = configured
                    with mock.patch.dict(os.environ, environment, clear=True):
                        leaf, receipt = prepare_targets(source, output, [])
                    parent = source / expected_name
                    self.assertTrue((parent / 'CACHEDIR.TAG').is_file())
                    self.assertTrue((leaf / 'CACHEDIR.TAG').is_file())
                    self.assertEqual(leaf, parent / 'coverage-required' / output.name)
                    self.assertEqual(list(receipt['commands']), ['target-parent-init', 'target-leaf-init'])
                    self.assertEqual(receipt['parent_selected'], str(source / configured) if configured and not Path(configured).is_absolute() else str(parent))
                    self.assertEqual(receipt['commands']['target-parent-init']['argv'][-1], receipt['parent_selected'])
                    self.assertEqual(receipt['commands']['target-leaf-init']['argv'][-1], str(leaf))

    def test_capture_parent_rejections_preserve_legacy_and_never_initialize_leaf(self):
        with tempfile.TemporaryDirectory() as directory:
            source, output, environment = self.target_fixture(directory, 'subject')
            legacy = source / 'target'
            legacy.mkdir()
            evidence = legacy / 'required-evidence.bin'
            evidence.write_text('preserve', encoding='utf-8')
            with mock.patch.dict(os.environ, environment, clear=True), self.assertRaisesRegex(Exception, 'command failed'):
                prepare_targets(source, output, [])
            self.assertEqual(evidence.read_text(encoding='utf-8'), 'preserve')
            self.assertFalse((legacy / 'CACHEDIR.TAG').exists())
            self.assertFalse((legacy / 'coverage-required').exists())

    def test_capture_parent_rejects_overlap_symlink_outside_and_source_before_leaf(self):
        with tempfile.TemporaryDirectory() as directory:
            source, output, environment = self.target_fixture(directory, 'subject')
            outside = source.parent / 'outside-target'
            real = source / 'real-target'
            real.mkdir()
            marker = real / 'evidence.bin'
            marker.write_text('keep', encoding='utf-8')
            selected = source / 'selected-target'
            selected.symlink_to(real, target_is_directory=True)
            cases = {
                'overlap': str(output),
                'symlink': str(selected),
                'outside': str(outside),
                'source': str(source / 'crates' / 'demo' / 'src'),
            }
            for name, configured in cases.items():
                with self.subTest(name=name), mock.patch.dict(os.environ, dict(environment, CARGO_TARGET_DIR=configured), clear=True):
                    with self.assertRaises(Exception):
                        prepare_targets(source, output, [])
            self.assertEqual(marker.read_text(encoding='utf-8'), 'keep')
            self.assertFalse((real / 'CACHEDIR.TAG').exists())
            self.assertFalse((outside / 'CACHEDIR.TAG').exists())
            self.assertFalse((source / 'crates' / 'demo' / 'src' / 'CACHEDIR.TAG').exists())

    def test_capture_cohort_leaf_is_fresh_and_ci_subject_stays_the_initializer_root(self):
        with tempfile.TemporaryDirectory() as directory:
            source, output, environment = self.target_fixture(directory, 'ci-subject')
            environment['CARGO_TARGET_DIR'] = 'selected-target'
            with mock.patch.dict(os.environ, environment, clear=True):
                leaf, receipt = prepare_targets(source, output, [])
                with self.assertRaisesRegex(Exception, 'output already exists'):
                    prepare_targets(source, output, [])
            self.assertEqual(receipt['commands']['target-parent-init']['argv'][3:5], ['--root', str(source)])
            self.assertEqual(receipt['commands']['target-leaf-init']['argv'][-1], str(leaf))
