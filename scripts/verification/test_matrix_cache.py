"""Docker のローカル専用キャッシュの境界を固定する。"""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts.verification import matrix_cache as cache
from scripts.verification.matrix_run import check_argv
from scripts.verification import probe_registry_cache as probe

ROOT = Path(__file__).resolve().parents[2]
IMAGE = 'sha256:'+'a'*64
PATHS = dict(cargo_volume='fresh-cargo', target_volume='fresh-target')


class CacheTests(unittest.TestCase):
    def test_probe_records_actual_limit_and_disk_usage_separately(self):
        sample = ('Cache hits    1393\nCache misses    0\nCache size   1 GiB\n'
                  'Max cache size    2 GiB\n1554316\t/var/cache/katana-rust/objects\n')
        result = probe.metrics(sample)
        self.assertEqual(result, dict(hits=1393, misses=0, kib=1554316, limit_mib=2048))
        self.assertEqual(probe.metrics(sample.replace('2 GiB', '512 MiB'))['limit_mib'], 512)
        with self.assertRaises(ValueError):
            probe.metrics(sample.replace('Max cache size', 'unknown'))

    def test_probe_cannot_mount_a_checkout_with_an_active_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            with probe.exclusive(root/'tmp/maintenance/verification-run.lock', root), \
                    patch.object(Path, 'cwd', return_value=root), patch.object(probe, 'docker') as docker:
                with self.assertRaises(BlockingIOError):
                    probe.run_probe(root/'probe')
                docker.assert_not_called()

    def test_untrusted_and_wrapper_environments_never_mount_cache(self):
        trusted = {'KCU_TRUSTED_LOCAL_CACHE': '1', 'KCU_SCCACHE_ARCHIVE': '/missing'}
        for env in ({}, {'KCU_SCCACHE_ARCHIVE': '/missing'}, {'KCU_TRUSTED_LOCAL_CACHE': '1'},
                    *(dict(trusted, **{key: '1'}) for key in
                      ('CI', 'GITHUB_EVENT_NAME', 'GITHUB_ACTIONS', 'RUSTC_WRAPPER', 'RUSTC_WORKSPACE_WRAPPER'))):
            with self.subTest(env=env), patch.dict(os.environ, env, clear=True):
                self.assertIsNone(cache.archive())

    def test_archive_must_match_and_not_be_a_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'sccache.tar.gz'
            path.write_bytes(b'not a release')
            with patch.dict(os.environ, KCU_TRUSTED_LOCAL_CACHE='1', KCU_SCCACHE_ARCHIVE=str(path), clear=True):
                with self.assertRaises(ValueError):
                    cache.archive()
                path.unlink()
                path.symlink_to(__file__)
                with self.assertRaises(ValueError):
                    cache.archive()

    def test_cached_matrix_is_offline_and_fetch_has_no_shared_objects(self):
        fetch = cache.fetch_argv(ROOT, IMAGE, PATHS)
        self.assertNotIn(cache.VOLUME, str(fetch))
        self.assertNotIn('fresh-target', str(fetch))
        argv = check_argv(ROOT, IMAGE, PATHS, 'matrix', Path('/pinned.tar.gz'))
        self.assertIn('fresh-target', str(argv))
        self.assertIn(cache.VOLUME, str(argv))
        self.assertEqual(argv[argv.index('--network') + 1], 'none')
        self.assertIn('CARGO_NET_OFFLINE=true', argv)
        self.assertIn('scripts/screenshot/linux/run-checks.sh', argv)
        self.assertNotIn(cache.VOLUME, str(check_argv(ROOT, IMAGE, PATHS, 'matrix')))

    def test_wrapper_selects_only_uninstrumented_external_rlibs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'sccache'
            path.write_text('#!/bin/sh\necho cached\n')
            path.chmod(0o755)
            env = dict(PATH=tmp+':/bin:/usr/bin', CARGO_HOME='/cargo', CARGO_PKG_NAME='serde',
                       CARGO_MANIFEST_DIR='/cargo/registry/src/index.crates.io-123/serde-1')
            def run(kind='lib', extra=(), **changes):
                cmd = ['bash', 'scripts/verification/registry-rustc.sh', '/bin/echo', '--crate-name',
                       'serde', '--crate-type', kind, *extra]
                return subprocess.check_output(cmd, env={**env, **changes}, text=True).strip()
            self.assertEqual(run(), 'cached')
            self.assertEqual(run('rlib'), 'cached')
            for actual in (run('bin'), run('proc-macro'), run(extra=['-Cinstrument-coverage']),
                           run(extra=['-C','incremental=/tmp']), run(CARGO_PRIMARY_PACKAGE='1'),
                           run(CARGO_PKG_NAME='katana-ui-core'), run(CARGO_MANIFEST_DIR='/workspace'),
                           run(extra=['--crate-type','cdylib'])):
                self.assertNotEqual(actual, 'cached')
