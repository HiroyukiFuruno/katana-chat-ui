"""Keep live users and container references outside cleanup authority."""
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from .resources import cleanup, docker_mounts, exclusive, lock_path, target_resource
from .test_support import CheckoutCase


class ParallelTests(CheckoutCase):
    def test_active_guard_blocks_preservation_and_removal(self):
        resource = target_resource(self.root, 'guard', None)
        saves = []
        with exclusive(lock_path(self.root), self.root):
            with self.assertRaises(BlockingIOError):
                cleanup(self.root, resource, lambda: saves.append('saved'))
        self.assertEqual(saves, [])
        self.assertTrue(Path(resource['path']).is_dir())

    def test_real_open_file_blocks_cleanup_until_last_user_exits(self):
        resource = target_resource(self.root, 'reader', None)
        target = Path(resource['path'])
        sentinel = target / 'held'
        sentinel.write_text('data')
        code = ('import sys; f=open(sys.argv[1]); print("ready",flush=True); '
                'sys.stdin.read(); f.close()')
        with subprocess.Popen([sys.executable, '-B', '-c', code, str(sentinel)],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:
            self.assertEqual(child.stdout.readline().strip(), 'ready')
            with self.assertRaisesRegex(RuntimeError, 'active users'):
                cleanup(self.root, resource, lambda: self.fail('must not copy active target'))
            self.assertEqual(sentinel.read_text(), 'data')
            child.stdin.close()
            self.assertEqual(child.wait(), 0)
        with patch('scripts.verification.resources.shutil.which', return_value=None):
            self.assertEqual(cleanup(self.root, resource, lambda: None), 'owned-target-removed')

    def test_container_mount_on_ancestor_prevents_removal(self):
        target = self.root / 'tmp/target'
        listing = subprocess.CompletedProcess([], 0, 'container-id\n', '')
        details = subprocess.CompletedProcess([], 0,
            '[{"Source":' + __import__('json').dumps(str(self.root)) + '}]\n', '')
        with patch('scripts.verification.resources.subprocess.run', side_effect=[listing, details]):
            self.assertTrue(docker_mounts(target))

    def test_vanished_container_requires_a_fresh_mount_snapshot(self):
        before = subprocess.CompletedProcess([], 0, 'old\n', '')
        after = subprocess.CompletedProcess([], 0, 'new\n', '')
        gone = subprocess.CalledProcessError(1, ['docker'], stderr='Error: No such object: old\n')
        mounted = subprocess.CompletedProcess([], 0, '[{"Source":"/tmp/preserved"}]\n', '')
        with patch('scripts.verification.resources.subprocess.run',
                   side_effect=[before, gone, after, mounted]):
            self.assertTrue(docker_mounts(Path('/tmp/preserved')))

    def test_unstable_or_incomplete_mount_snapshot_fails_closed(self):
        listing = subprocess.CompletedProcess([], 0, 'old\n', '')
        missing = subprocess.CompletedProcess([], 0, '', '')
        fail = subprocess.CalledProcessError(1, ['docker'], stderr='Error: No such object: old\n')
        for values in ([listing, fail, listing], [listing, missing]):
            with patch('scripts.verification.resources.subprocess.run', side_effect=values):
                with self.assertRaises((RuntimeError, subprocess.CalledProcessError)):
                    docker_mounts(self.root / 'tmp/target')

    def test_unavailable_container_inspection_is_not_treated_as_empty(self):
        with patch('scripts.verification.resources.subprocess.run',
                   side_effect=subprocess.CalledProcessError(1, ['docker'])):
            with self.assertRaises(subprocess.CalledProcessError):
                docker_mounts(self.root / 'tmp/target')
