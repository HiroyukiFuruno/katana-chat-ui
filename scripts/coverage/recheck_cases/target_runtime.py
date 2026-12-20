from ._recheck_test_support import (
    AdmissionTestSupport, Path, ROOT, mock,
    native_run, os, subprocess, sys,
    tempfile, unit_environment,
)


class TargetRuntimeTests(AdmissionTestSupport):
    def test_native_supervisor_uses_ci_subject_target_without_resolving(self):
        from io_paths import IdentityIO
        from unit_native_roles import IMAGE

        subject = Path('/UNIT/native-ci-subject')
        output = subject / 'tmp/coverage-required/native/123-1'
        argv = [
            str(output), '--workspace', str(subject),
            '--source-snapshot', '/UNIT/snapshot.json', '--source-snapshot-sha256', 'a' * 64,
            '--reviewed-anchor', '/UNIT/anchor.json', '--reviewed-anchor-sha256', 'b' * 64,
            '--canonical-cargo', '/UNIT/cargo', '--image-id', IMAGE,
            '--image-receipt', '/UNIT/image.json', '--image-receipt-sha256', 'c' * 64,
            '--cohort-id', '123-1', '--code-origin', '/UNIT/code.json',
            '--code-origin-sha256', 'd' * 64, '--execution-source', '/UNIT/source.json',
            '--execution-source-sha256', 'e' * 64,
        ]
        selections = {
            'default': (None, subject / 'target'),
            'relative': ('cache/../selected-target', subject / 'cache/../selected-target'),
            'absolute': ('/UNIT/explicit-target', Path('/UNIT/explicit-target')),
        }

        class Reexecuted(Exception):
            pass

        for name, (configured, expected) in selections.items():
            captured = []

            def reexec(executable, arguments):
                captured.append((executable, arguments))
                raise Reexecuted()

            environment = {'PYTHONDONTWRITEBYTECODE': '1'}
            if configured is not None:
                environment['CARGO_TARGET_DIR'] = configured
            with self.subTest(name=name), mock.patch.dict(os.environ, environment, clear=True), \
                    mock.patch('safe_output.fresh_output'), \
                    mock.patch.object(native_run, 'command', side_effect=AssertionError), \
                    mock.patch.object(native_run.os, 'execv', side_effect=reexec), \
                    self.assertRaises(Reexecuted):
                native_run.run_native(argv, native_run.parse_args(argv), io=IdentityIO())
            executable, arguments = captured[0]
            self.assertEqual(executable, sys.executable)
            self.assertEqual(arguments[5:9], [
                '--root', str(subject), '--target-dir', str(expected),
            ])
            self.assertEqual(arguments[arguments.index('--') + 1:][:5], [
                sys.executable, '-I', '-S', '-B', str(ROOT / 'scripts/coverage/native/run.py'),
            ])

    def test_nonempty_untagged_default_target_is_rejected_by_existing_initializer(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(['git', 'init', '--quiet', str(root)], check=True)
            target = root / 'target'
            target.mkdir()
            preserved = target / 'old-evidence.bin'
            preserved.write_text('preserve', encoding='utf-8')
            environment = dict(os.environ)
            environment['PYTHONDONTWRITEBYTECODE'] = '1'
            result = subprocess.run(
                [sys.executable, '-B', str(ROOT / 'scripts/maintenance/init-cargo-target.py'),
                 '--root', str(root), '--target-dir', 'target'],
                env=environment, capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn('ownership tag missing or invalid', result.stderr)
            self.assertEqual(preserved.read_text(encoding='utf-8'), 'preserve')
            self.assertFalse((target / 'CACHEDIR.TAG').exists())

    def test_selected_untagged_target_is_rejected_without_touching_legacy_default_target(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(['git', 'init', '--quiet', str(root)], check=True)
            legacy = root / 'target'
            legacy.mkdir()
            legacy_evidence = legacy / 'legacy-evidence.bin'
            legacy_evidence.write_text('legacy', encoding='utf-8')
            selected = root / 'selected-target'
            selected.mkdir()
            selected_evidence = selected / 'selected-evidence.bin'
            selected_evidence.write_text('selected', encoding='utf-8')
            environment = dict(os.environ)
            environment['PYTHONDONTWRITEBYTECODE'] = '1'
            result = subprocess.run(
                [sys.executable, '-B', str(ROOT / 'scripts/maintenance/init-cargo-target.py'),
                 '--root', str(root), '--target-dir', 'selected-target'],
                env=environment, capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn('ownership tag missing or invalid', result.stderr)
            self.assertEqual(selected_evidence.read_text(encoding='utf-8'), 'selected')
            self.assertFalse((selected / 'CACHEDIR.TAG').exists())
            self.assertEqual(legacy_evidence.read_text(encoding='utf-8'), 'legacy')
            self.assertFalse((legacy / 'CACHEDIR.TAG').exists())

    def test_selected_symlink_target_is_rejected_before_docker(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            subprocess.run(['git', 'init', '--quiet', str(root)], check=True)
            real = root / 'real-target'
            real.mkdir()
            marker = real / 'preserved-evidence.bin'
            marker.write_text('keep', encoding='utf-8')
            selected = root / 'selected-target'
            selected.symlink_to(real, target_is_directory=True)
            commands = root / 'commands'
            commands.mkdir()
            docker = commands / 'docker'
            docker.write_text('#!/bin/sh\nprintf docker >> "$KCU_UNIT_DOCKER_MARKER"\nexit 97\n')
            docker.chmod(0o755)
            docker_marker = root / 'docker-invoked'
            environment = dict(os.environ)
            environment.update({
                'PATH': str(commands) + os.pathsep + environment['PATH'],
                'PYTHONDONTWRITEBYTECODE': '1',
                'KCU_UNIT_DOCKER_MARKER': str(docker_marker),
            })
            result = subprocess.run(
                [sys.executable, '-I', '-S', '-B',
                 str(ROOT / 'scripts/maintenance/init-cargo-target.py'),
                 '--root', str(root), '--target-dir', str(selected), '--',
                 sys.executable, '-I', '-S', '-B', '-c', 'pass'],
                env=environment, capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn('target path contains symlink', result.stderr)
            self.assertEqual(marker.read_text(encoding='utf-8'), 'keep')
            self.assertFalse((real / 'CACHEDIR.TAG').exists())
            self.assertFalse(docker_marker.exists())

    def test_selected_target_drives_initializer_and_cpu_harness_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            absolute = str(Path(directory) / 'absolute-target')
            for index, selected in enumerate((None, 'selected/relative-target', absolute)):
                expected_target = selected or 'target'
                with self.subTest(selected=expected_target):
                    stub_root = Path(directory) / str(index)
                    stub_root.mkdir()
                    environment, marker = unit_environment(stub_root)
                    if selected is None:
                        environment.pop('CARGO_TARGET_DIR', None)
                    else:
                        environment['CARGO_TARGET_DIR'] = selected
                    target_value = subprocess.run(
                        ['just', '--evaluate', 'CARGO_TARGET_DIR'], cwd=ROOT,
                        env=environment, capture_output=True, text=True, check=True,
                    )
                    initializer = subprocess.run(
                        ['just', 'recheck-admission-target-init'], cwd=ROOT,
                        env=environment, capture_output=True, text=True, check=False,
                    )
                    cpu_harness = subprocess.run(
                        ['just', '--show', 'harness-screenshot-matrix-check'], cwd=ROOT,
                        env=environment, capture_output=True, text=True, check=True,
                    )
                    self.assertEqual(target_value.stdout, expected_target)
                    self.assertNotEqual(initializer.returncode, 0)
                    rtk_commands = Path(environment['KCU_UNIT_RTK_MARKER']).read_text()
                    self.assertIn('init-cargo-target.py', rtk_commands)
                    self.assertIn(expected_target, rtk_commands)
                    self.assertIn(
                        'CARGO_TARGET_DIR=' + (selected if selected is not None else '__UNSET__'),
                        rtk_commands,
                    )
                    self.assertIn('quote(CARGO_TARGET_DIR)', cpu_harness.stdout)
                    self.assertIn('/harness-screenshots', cpu_harness.stdout)
                    self.assertFalse(marker.exists())
