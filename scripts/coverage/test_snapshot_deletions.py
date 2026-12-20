"""Source集合の削除を実Gitで検査し、必須lockとsymlink拒否を維持する。"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import FIXTURE, LOCKS, snapshot
from artifacts import InvalidEvidence


class SnapshotDeletionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.git('init', '--quiet')
        self.git('config', 'user.name', 'snapshot unit')
        self.git('config', 'user.email', 'unit@example.invalid')
        for name in (*LOCKS, FIXTURE, 'sample.rs'):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('fixture\n')
        self.git('add', '.')
        self.git('commit', '--quiet', '-m', 'source fixture')

    def git(self, *args):
        return subprocess.run(
            ['git', '-C', str(self.root), *args], check=True, capture_output=True,
            env={key: value for key, value in os.environ.items() if not key.startswith('GIT_')},
        )

    def test_mac_packet_preserves_verified_head_and_git_identity(self):
        from common_chain import bind_source, mac_binding
        _, _, base, _, binding = bind_source(self.root, True)
        original = dict(binding)
        packet = mac_binding(base, binding)
        self.assertEqual(packet['base_head'], self.git('rev-parse', 'HEAD').stdout.decode().strip())
        self.assertEqual(packet['candidate_head'], base)
        self.assertEqual(packet, dict(original, base_head=base))
        self.assertEqual(binding, original)
        with self.assertRaises(InvalidEvidence):
            mac_binding('0' * 40, binding)

    def test_shared_subtrees_retain_each_path_and_reject_changed_content(self):
        from common_chain import bind_source
        for name in ('alpha', 'beta'):
            path = self.root / name / 'inner' / 'file.rs'
            path.parent.mkdir(parents=True)
            path.write_text('identical')
        self.git('add', 'alpha', 'beta')
        self.git('commit', '--quiet', '-m', 'shared subtree fixture')
        hashes, _, _, _, binding = bind_source(self.root, True)
        self.assertEqual(binding['paths'], len(hashes))
        self.assertEqual(hashes['alpha/inner/file.rs'], hashes['beta/inner/file.rs'])
        (self.root / 'beta/inner/file.rs').write_text('changed')
        with self.assertRaises(InvalidEvidence):
            bind_source(self.root, True)

    def test_unstaged_deletion_changes_source_set_and_matches_staged_deletion(self):
        before = snapshot(self.root)
        (self.root / 'sample.rs').unlink()
        after = snapshot(self.root)
        self.assertNotEqual(before, after)
        self.assertEqual(set(before) - set(after), {'sample.rs'})
        self.git('add', '-u', 'sample.rs')
        self.assertEqual(snapshot(self.root), after)

    def test_deleted_lock_is_still_rejected(self):
        (self.root / 'Cargo.lock').unlink()
        with self.assertRaisesRegex(InvalidEvidence, 'all seven locks required'):
            snapshot(self.root)

    def test_dangling_source_symlink_is_still_rejected(self):
        (self.root / 'sample.rs').unlink()
        (self.root / 'sample.rs').symlink_to(self.root / 'absent.rs')
        with self.assertRaises(InvalidEvidence):
            snapshot(self.root)


if __name__ == '__main__':
    unittest.main()
