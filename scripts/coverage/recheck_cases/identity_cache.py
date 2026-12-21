from ._recheck_test_support import (
    ADMISSION, AdmissionTestSupport, Path, RECHECK_ROLES,
    ROLE_NAMES, ROOT, build, execution_paths,
    json, mock, os, record,
    role_sources, subprocess, tempfile,
)


class IdentityCacheTests(AdmissionTestSupport):
    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.dict(os.environ, KCU_TRUSTED_LOCAL_CACHE='0'))
        (ROOT / 'tmp/verification/recheck-admission').mkdir(parents=True, exist_ok=True)

    def test_ci_origin_uses_workflow_sha_from_actions(self):
        with mock.patch.dict(os.environ, GITHUB_ACTIONS='true', GITHUB_WORKFLOW_SHA='a' * 40):
            with mock.patch.object(ADMISSION, 'create_origin', return_value={}) as origin:
                with tempfile.TemporaryDirectory() as output:
                    ADMISSION.bind_code_origin(ROOT, output, {'path': 'fixture'})
            self.assertEqual(origin.call_args.args[3], {'workflow_sha': 'a' * 40})

    def test_ci_origin_refuses_missing_workflow_sha(self):
        with mock.patch.dict(os.environ, {'GITHUB_ACTIONS': 'true'}, clear=True):
            with self.assertRaisesRegex(KeyError, 'GITHUB_WORKFLOW_SHA'):
                ADMISSION.bind_code_origin(ROOT, ROOT, {})

    def test_source_mismatch_refuses_probe_before_callback(self):
        builds = [record(role) for role in RECHECK_ROLES]
        builds[1]['source_files'][next(iter(builds[1]['source_files']))] = 'b' * 64
        invoked = []
        with self.assertRaisesRegex(Exception, 'source SHA differs'):
            ADMISSION.probe_after_current_builds(builds, {name: 'a' * 64 for role in RECHECK_ROLES for name in role_sources(role)},
                lambda: invoked.append('probe'))
        self.assertEqual(invoked, [])

    def test_current_builds_allow_only_two_declared_roles(self):
        builds = [record(role) for role in RECHECK_ROLES]
        hashes = {name: 'a' * 64 for role in RECHECK_ROLES for name in role_sources(role)}
        ADMISSION.require_current_builds(builds, hashes)
        with self.assertRaisesRegex(Exception, 'recheck roles differ'):
            ADMISSION.require_current_builds([builds[0]], hashes)

    def test_formal_builder_default_remains_exact_four_roles(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(build.requested_roles(), ROLE_NAMES)
        with mock.patch.dict(os.environ, {'KCU_RECHECK_ADMISSION': '1'}, clear=True):
            self.assertEqual(build.requested_roles(), RECHECK_ROLES)

    def test_cache_reuse_requires_the_original_canonical_cargo_path(self):
        with self.assertRaisesRegex(Exception, 'explicit canonical cargo'):
            ADMISSION.cache_settings('1795797865352543000-2323', None)
        self.assertEqual(
            ADMISSION.cache_settings('1795797865352543000-2323', '/Users/unit/.cargo'),
            'kcu-native4-1795797865352543000-2323-cargo',
        )

    def test_default_cache_is_stable_for_the_same_inputs(self):
        first = ADMISSION.default_cache(ROOT, 'sha256:image-a', '/Users/unit/.cargo')
        second = ADMISSION.default_cache(ROOT, 'sha256:image-a', '/Users/unit/.cargo')
        self.assertEqual(first, second)
        cargo, binding = first
        self.assertEqual(set(binding), {'repository', 'image_id', 'canonical_cargo', 'cargo_volume'})
        self.assertEqual(cargo, binding['cargo_volume'])
        self.assertTrue(cargo.startswith('kcu-native4-'))

    def test_default_cache_separates_repository_and_image(self):
        base = ADMISSION.default_cache(ROOT, 'sha256:image-a', '/Users/unit/.cargo')[0]
        with tempfile.TemporaryDirectory(dir=ROOT / 'tmp/verification/recheck-admission') as directory:
            other_repository = ADMISSION.default_cache(Path(directory), 'sha256:image-a', '/Users/unit/.cargo')[0]
        other_image = ADMISSION.default_cache(ROOT, 'sha256:image-b', '/Users/unit/.cargo')[0]
        self.assertNotEqual(base, other_repository)
        self.assertNotEqual(base, other_image)

    def test_cache_is_cargo_only_and_fresh_target_is_cleaned(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            cargo, binding = ADMISSION.default_cache(ROOT, 'sha256:image-a', '/Users/unit/.cargo')
            paths = execution_paths(str(ROOT), str(output), '1-1', str(ROOT))
            argv = ADMISSION.admission_argv('probe', paths, 'sha256:image-a', ROOT, '/Users/unit/.cargo', cargo)
            self.assertIn('type=volume,src=' + paths['target_volume'] + ',dst=/cov-target,readonly', argv)
            self.assertIn('type=volume,src=' + cargo + ',dst=/cov-cargo,readonly', argv)
            self.assertNotIn('target_volume', binding)
            self.assertNotIn('pass', json.dumps(binding, sort_keys=True).lower())
            completed = subprocess.CompletedProcess(['docker'], 0, stdout='', stderr='')
            with mock.patch.object(ADMISSION.subprocess, 'run', return_value=completed) as run:
                ADMISSION.remove_target_volume(output, paths)
            self.assertEqual(run.call_args.args[0], ['docker', 'volume', 'rm', paths['target_volume']])
            self.assertEqual(json.loads((output / 'target-volume-cleanup.json').read_text())['volume'], paths['target_volume'])

    def test_cache_cohort_cannot_override_the_fresh_target(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            first = execution_paths(str(ROOT), str(output), '1-1', str(ROOT))
            second = execution_paths(str(ROOT), str(output), '2-1', str(ROOT))
            cargo = ADMISSION.cache_settings('1795797865352543000-2323', '/Users/unit/.cargo')
            argv = ADMISSION.admission_argv('probe', second, 'sha256:image-a', ROOT, '/Users/unit/.cargo', cargo)
            self.assertNotEqual(first['target_volume'], second['target_volume'])
            self.assertIn('type=volume,src=' + second['target_volume'] + ',dst=/cov-target,readonly', argv)
            self.assertNotIn(first['target_volume'], argv)
            self.assertIn('type=volume,src=' + cargo + ',dst=/cov-cargo,readonly', argv)

    def test_code_origin_binds_current_source_closure(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'tmp/verification/recheck-admission') as directory:
            output = Path(directory)
            seal = ADMISSION.source_record(output, ADMISSION.snapshot(ROOT))
            with mock.patch.dict(os.environ, GITHUB_ACTIONS='false'):
                origin = ADMISSION.bind_code_origin(ROOT, output, seal)
            self.assertEqual(origin['kind'], 'local-worktree')
            self.assertEqual(origin['source_snapshot'], seal)
            self.assertEqual(json.loads((output / 'code-origin.json').read_text())['code_root'], str(ROOT))

    def test_trusted_cache_tracks_runtime_without_rebinding_image(self):
        def cache(label, layer='1', config='x', **environment):
            image = 'sha256:' + label * 64
            row = dict(Id=image, Os='linux', Architecture='arm64', Config={'User': config},
                       RootFS=dict(Type='layers', Layers=['sha256:' + layer * 64]))
            with mock.patch.dict(os.environ, dict(KCU_TRUSTED_LOCAL_CACHE='1', **environment), clear=True):
                with mock.patch('recheck_cache.inspect_image', return_value=row):
                    return ADMISSION.default_cache(ROOT, image, '/Users/unit/.cargo')

        first, first_binding = cache('a')
        second, second_binding = cache('b')
        self.assertEqual(first, second)
        self.assertNotEqual(first_binding['image_id'], second_binding['image_id'])
        self.assertEqual(first_binding['runtime_sha256'], second_binding['runtime_sha256'])
        self.assertNotEqual(first, cache('a', layer='2')[0])
        self.assertNotEqual(first, cache('a', config='y')[0])
        for marker in ['CI', 'GITHUB_ACTIONS', 'GITHUB_EVENT_NAME']:
            self.assertNotEqual(first, cache('a', **{marker: 'true'})[0])
        with self.assertRaises(ValueError):
            cache('a', layer='x')

    def test_trusted_cache_rejects_mismatched_inspection(self):
        with mock.patch.dict(os.environ, {'KCU_TRUSTED_LOCAL_CACHE': '1'}, clear=True):
            with mock.patch('recheck_cache.inspect_image', return_value={'Id': 'wrong'}):
                with self.assertRaisesRegex(ValueError, 'image differs'):
                    ADMISSION.default_cache(ROOT, 'sha256:' + 'a' * 64, '/Users/unit/.cargo')
