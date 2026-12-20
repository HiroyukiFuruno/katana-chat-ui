"""Real Cargo regression case kept in the aggregate guard test entry."""

import os
import subprocess
import tempfile
import sys

from test_cargo_guard_support import CargoGuardFixture, ROOT


class CargoGuardIntegrationTests(CargoGuardFixture):
    def test_real_cargo_target_initialization_regression(self) -> None:
        log_path = ROOT / "tmp/maintenance/cargo-guard-integration.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        # 正式検査では一時パッケージも親の Cargo workspace 配下に作られる。
        with (
            tempfile.TemporaryDirectory(dir=log_path.parent) as nested,
            log_path.open("w", encoding="utf-8") as log,
        ):
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts/maintenance/test-cargo-guard-integration.py")],
                cwd=ROOT, env=dict(os.environ, TMPDIR=nested), stdout=log, stderr=subprocess.STDOUT, check=False,
            )
        self.assertEqual(0, result.returncode, f"see {log_path}")
