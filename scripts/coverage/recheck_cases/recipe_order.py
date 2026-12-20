from ._recheck_test_support import (
    AdmissionTestSupport, Path, ROOT, cargo_stage_failure_environment,
    initializer_success_environment, json, lint_failure_environment, rtk_stage_failure_environment,
    subprocess, tempfile, unit_environment,
)


class RecipeOrderTests(AdmissionTestSupport):
    def test_check_stops_before_heavy_recipe_after_preflight_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sentinel = root / 'heavy-started'
            justfile = root / 'Justfile'
            justfile.write_text(
                'check: recheck-admission\n    just heavy\n\n'
                'recheck-admission:\n    false\n\n'
                'heavy:\n    touch ' + str(sentinel) + '\n'
            )
            result = subprocess.run(['just', '--justfile', str(justfile), 'check'], cwd=root,
                capture_output=True, text=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(sentinel.exists())

    def test_unit_subprocess_environment_refuses_docker_before_any_engine_start(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            environment, marker = unit_environment(root)
            justfile = root / 'Justfile'
            justfile.write_text('check:\n    docker build must-not-start\n')
            result = subprocess.run(['just', '--justfile', str(justfile), 'check'], cwd=root,
                env=environment, capture_output=True, text=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(marker.read_text(), 'build must-not-start\n')

    def test_public_entrypoints_order_settings_quality_and_native_preflight(self):
        with tempfile.TemporaryDirectory() as directory:
            environment, marker = unit_environment(directory)
            result = subprocess.run(['just', '--dump', '--dump-format', 'json'], cwd=ROOT,
                env=environment, capture_output=True, text=True, check=True)
            self.assertFalse(marker.exists())
            recipes = json.loads(result.stdout)['recipes']
            self.assertEqual(
                [row['recipe'] for row in recipes['recheck-admission-settings']['dependencies']], []
            )
            self.assertEqual(
                [row['recipe'] for row in recipes['recheck-admission-target-init']['dependencies']],
                ['recheck-admission-settings'],
            )
            self.assertEqual(
                [row['recipe'] for row in recipes['recheck-admission-quality']['dependencies']],
                [
                    'recheck-admission-target-init', 'fmt-check', 'lint', 'unit-test', 'ast-lint',
                    'build-cache-guard-check', 'repository-maintenance-check',
                ],
            )
            self.assertEqual(
                [row['recipe'] for row in recipes['recheck-admission']['dependencies']],
                ['recheck-admission-target-init'],
            )
            self.assertEqual(
                [row['recipe'] for row in recipes['check']['dependencies']][:2],
                ['recheck-admission-quality', 'recheck-admission'],
            )
            self.assertEqual(
                [row['recipe'] for row in recipes['check-macos']['dependencies']][:2],
                ['recheck-admission-quality', 'recheck-admission'],
            )
            self.assertEqual(
                [row['recipe'] for row in recipes['coverage']['dependencies']],
                ['recheck-admission-quality', 'recheck-admission'],
            )
            self.assertEqual(
                [row['recipe'] for row in recipes['check-native-linux-aarch64']['dependencies']][0],
                'recheck-admission',
            )

    def test_invalid_coverage_threshold_stops_quality_and_controller(self):
        with tempfile.TemporaryDirectory() as directory:
            environment, marker, cargo_marker = lint_failure_environment(directory)
            for value in ('99', 'invalid'):
                result = subprocess.run(['just', 'COVERAGE_MIN_LINES=' + value, 'check'], cwd=ROOT,
                    env=environment, capture_output=True, text=True, check=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('coverage requires 100%', result.stderr)
                self.assertNotIn('recheck_admission.py', result.stdout + result.stderr)
            self.assertFalse(marker.exists())
            self.assertFalse(cargo_marker.exists())
            self.assertFalse(Path(environment['KCU_UNIT_RTK_MARKER']).exists())

    def test_initializer_failure_stops_cargo_controller_and_native_before_docker(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'tmp') as directory:
            environment, marker, rtk_marker = rtk_stage_failure_environment(directory, 'init')
            environment['CARGO_TARGET_DIR'] = 'selected/target'
            result = subprocess.run(['just', 'check'], cwd=ROOT,
                env=environment, capture_output=True, text=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            marker_contents = rtk_marker.read_text()
            self.assertIn('init-cargo-target.py', marker_contents)
            self.assertIn('selected/target', marker_contents)
            self.assertNotIn('recheck_admission.py', marker_contents)
            self.assertFalse(Path(environment['KCU_UNIT_CARGO_MARKER']).exists())
            self.assertFalse(marker.exists())

    def test_initializer_success_is_a_unit_stub_before_fmt_failure(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'tmp') as directory:
            environment, marker = initializer_success_environment(directory)
            environment['CARGO_TARGET_DIR'] = 'selected/target'
            result = subprocess.run(['just', 'check'], cwd=ROOT,
                env=environment, capture_output=True, text=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            rtk_marker = Path(environment['KCU_UNIT_RTK_MARKER'])
            self.assertIn('init-cargo-target.py', rtk_marker.read_text())
            self.assertIn('selected/target', rtk_marker.read_text())
            self.assertNotIn('recheck_admission.py', rtk_marker.read_text())
            self.assertIn('fmt --all', Path(environment['KCU_UNIT_CARGO_MARKER']).read_text())
            self.assertFalse(marker.exists())

    def test_workspace_fmt_and_lint_failures_stop_controller_and_native_before_docker(self):
        for stage, expected in (('all', 'fmt --all'), ('lint', 'clippy ')):
            with self.subTest(stage=stage), tempfile.TemporaryDirectory(dir=ROOT / 'tmp') as directory:
                environment, marker, cargo_marker = cargo_stage_failure_environment(directory, stage)
                result = subprocess.run(['just', 'check'], cwd=ROOT,
                    env=environment, capture_output=True, text=True, check=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(expected, cargo_marker.read_text())
                self.assertFalse(marker.exists())
                rtk_commands = Path(environment['KCU_UNIT_RTK_MARKER']).read_text()
                self.assertIn('init-cargo-target.py', rtk_commands)
                self.assertNotIn('recheck_admission.py', rtk_commands)

    def test_workspace_unit_and_ast_failures_stop_controller_and_native_before_docker(self):
        for stage, expected in (
            ('unit', 'test --workspace --all-targets --all-features'),
            ('ast', '-p kcu-linter --test ast_linter'),
        ):
            with self.subTest(stage=stage), tempfile.TemporaryDirectory(dir=ROOT / 'tmp') as directory:
                environment, marker, cargo_marker = cargo_stage_failure_environment(directory, stage)
                result = subprocess.run(['just', 'check'], cwd=ROOT,
                    env=environment, capture_output=True, text=True, check=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(expected, cargo_marker.read_text())
                self.assertFalse(marker.exists())
                rtk_commands = Path(environment['KCU_UNIT_RTK_MARKER']).read_text()
                self.assertIn('init-cargo-target.py', rtk_commands)
                self.assertNotIn('recheck_admission.py', rtk_commands)

    def test_workspace_build_cache_and_repository_failures_stop_controller_and_native(self):
        for stage, expected in (
            ('build-cache', 'scripts/maintenance/test-cargo-guard.py'),
            ('repository', 'scripts.hooks.test_issue_gate'),
        ):
            with self.subTest(stage=stage), tempfile.TemporaryDirectory(dir=ROOT / 'tmp') as directory:
                environment, marker, rtk_marker = rtk_stage_failure_environment(directory, stage)
                result = subprocess.run(['just', 'check'], cwd=ROOT,
                    env=environment, capture_output=True, text=True, check=False)
                self.assertNotEqual(result.returncode, 0)
                marker_contents = rtk_marker.read_text()
                self.assertIn(expected, marker_contents)
                self.assertNotIn('recheck_admission.py', marker_contents)
                self.assertFalse(marker.exists())

    def test_recheck_recipe_executes_controller_directly_not_through_cargo_guard(self):
        with tempfile.TemporaryDirectory() as directory:
            environment, marker = unit_environment(directory)
            result = subprocess.run(['just', '--show', 'recheck-admission'], cwd=ROOT,
                env=environment, capture_output=True, text=True, check=True)
            self.assertIn('python3 -B scripts/maintenance/recheck_admission.py --source', result.stdout)
            self.assertNotIn('cargo-guard', result.stdout)
            self.assertFalse(marker.exists())

    def test_just_deduplicates_settings_quality_and_controller_across_check_and_macos(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            log = root / 'order'
            justfile = root / 'Justfile'
            justfile.write_text(
                'check: quality controller mac\n\n'
                'settings:\n    echo settings >> ' + str(log) + '\n\n'
                'target-init: settings\n    echo target-init >> ' + str(log) + '\n\n'
                'quality: target-init fmt lint unit ast build-cache repository\n    echo quality >> ' + str(log) + '\n\n'
                'fmt:\n    echo fmt >> ' + str(log) + '\n\n'
                'lint:\n    echo lint >> ' + str(log) + '\n\n'
                'unit:\n    echo unit >> ' + str(log) + '\n\n'
                'ast:\n    echo ast >> ' + str(log) + '\n\n'
                'build-cache:\n    echo build-cache >> ' + str(log) + '\n\n'
                'repository:\n    echo repository >> ' + str(log) + '\n\n'
                'controller: target-init\n    echo controller >> ' + str(log) + '\n\n'
                'mac: quality controller fmt lint unit ast build-cache repository\n    echo mac >> ' + str(log) + '\n'
            )
            environment, marker = unit_environment(root)
            subprocess.run(['just', '--justfile', str(justfile), 'check'], cwd=root, env=environment, check=True)
            self.assertFalse(marker.exists())
            self.assertEqual(log.read_text().splitlines(), [
                'settings', 'target-init', 'fmt', 'lint', 'unit', 'ast', 'build-cache', 'repository',
                'quality', 'controller', 'mac',
            ])
