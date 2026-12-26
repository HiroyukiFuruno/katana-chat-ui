"""Small real Git checkouts for verification lifecycle unit tests."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from .records import LOCKS


class CheckoutCase(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True,
                       capture_output=True)
        (self.root / '.gitignore').write_text('tmp/\n')
        toolchain = Path(__file__).resolve().parents[2] / 'rust-toolchain.toml'
        (self.root / toolchain.name).write_bytes(toolchain.read_bytes())
        for name in LOCKS:
            lock = self.root / name
            lock.parent.mkdir(parents=True, exist_ok=True)
            lock.write_text('unit lock\n')
            lock.with_suffix('.toml').write_text('unit manifest\n')
        subprocess.run(['git', '-C', str(self.root), 'add', '.'], check=True,
                       capture_output=True)
        subprocess.run(['git', '-C', str(self.root), '-c', 'user.name=Unit Fixture',
                        '-c', 'user.email=unit@example.invalid', 'commit', '-qm', 'fixture'],
                       check=True, capture_output=True)

    def output(self):
        path = self.root / 'evidence'
        path.mkdir()
        return path
