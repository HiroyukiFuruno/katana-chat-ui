"""UNIT source-binding recipes for default and code-root native stages."""
import unittest
from native_roles import FOCUS_BINARY, ROLE_NAMES, build_argv, focus_paths
from native_stages import execution_paths, stage_argv


IMAGE = "sha256:" + "1" * 64
SEAL = "a" * 64
SOURCE = "b" * 64
HELPERS = (
    "driver", "support", "observations", "display", "boot", "wrapper", "verify",
    "binary", "compiler-receipt", "build-receipt", "program", "consumer-manifest", "consumer-lock",
)


class NativeCodeRootBindingTests(unittest.TestCase):
    def paths(self, code_root=None):
        return execution_paths("/UNIT/source", "/UNIT/output", "123-1", code_root)

    def focus(self, paths):
        return stage_argv("focus", paths, IMAGE, "/UNIT/canonical", "/UNIT/cargo",
                          seal=SEAL, source_sha=SOURCE)

    @staticmethod
    def values(argv, flag):
        return [argv[index + 1] for index, value in enumerate(argv) if value == flag]

    def test_focus_stage_binds_code_root_without_rebinding_subject_or_binary(self):
        default = self.focus(self.paths())
        rooted = self.focus(self.paths("/UNIT/code"))
        default_mounts = self.values(default, "--mount")
        rooted_mounts = self.values(rooted, "--mount")
        self.assertIn("type=bind,src=/UNIT/source,dst=/workspace,readonly", default_mounts)
        self.assertIn("type=bind,src=/UNIT/source,dst=/workspace,readonly", rooted_mounts)
        self.assertIn("type=bind,src=/UNIT/code/scripts,dst=/tools/scripts,readonly", rooted_mounts)
        self.assertIn("type=bind,src=/UNIT/output,dst=/artifacts", rooted_mounts)
        self.assertIn("type=bind,src=/UNIT/source/tmp/coverage-required/native-snapshots/123-1,dst="
                      + "/cov-target/aarch64-unknown-linux-gnu/release/examples,readonly", rooted_mounts)
        self.assertNotIn("type=bind,src=/UNIT/code/scripts,dst=/tools/scripts,readonly", default_mounts)
        self.assertNotEqual(default, rooted)
        self.assertIn("KCU_IME_DRIVER=/workspace/scripts/coverage/native/focus/driver.py", default)
        self.assertIn("KCU_IME_DRIVER=/tools/scripts/coverage/native/focus/driver.py", rooted)
        self.assertIn("KCU_COVERAGE_SUBJECT_ROOT=/workspace", rooted)
        self.assertIn("KCU_COVERAGE_CODE_ROOT=/tools", rooted)
        self.assertNotIn("KCU_COVERAGE_CODE_ROOT=/tools", default)
        self.assertIn("exec bash /workspace/scripts/coverage/native/focus/run-sealed.sh", default[-1])
        self.assertIn("exec bash /tools/scripts/coverage/native/focus/run-sealed.sh", rooted[-1])

    def test_code_root_rebinds_every_stage_tail_and_keeps_thirteen_focus_roles(self):
        paths = self.paths("/UNIT/code")
        for stage in ("fetch", "build", "probe", "export", "recover"):
            argv = stage_argv(stage, paths, IMAGE, "/UNIT/canonical", "/UNIT/cargo")
            self.assertFalse(any("/workspace/scripts/" in value for value in argv))
            self.assertTrue(any(value.startswith("/tools/scripts/") for value in argv))
            self.assertIn("type=bind,src=/UNIT/code/scripts,dst=/tools/scripts,readonly", argv)
            self.assertIn("type=bind,src=/UNIT/source,dst=/workspace,readonly", argv)
            self.assertIn("KCU_COVERAGE_SUBJECT_ROOT=/workspace", self.values(argv, "--env"))
            self.assertIn("KCU_COVERAGE_CODE_ROOT=/tools", self.values(argv, "--env"))
        self.assertEqual(tuple(focus_paths()), HELPERS)
        tools_paths = focus_paths("/tools")
        self.assertEqual(tools_paths["binary"], FOCUS_BINARY)
        self.assertTrue(all(path.startswith("/tools/scripts/coverage/native/focus/")
                            for name, path in tools_paths.items() if name in HELPERS[:7]))
        self.assertEqual(tools_paths["program"],
                         "/workspace/tools/manual-host-floem/examples/native_focus_contract.rs")


class NativeBuildJobsTests(unittest.TestCase):
    def test_cargo_uses_build_container_job_budget(self):
        paths = execution_paths('/src', '/out', '1-1')
        stage = stage_argv('build', paths, 'sha256:' + '1' * 64, '/src', '/cargo')
        cpu = stage[stage.index('--cpus') + 1]
        self.assertEqual(cpu, '3')
        self.assertIn('CARGO_BUILD_JOBS=' + cpu, stage)
        for role in ROLE_NAMES:
            with self.subTest(role=role):
                args = build_argv(role)
                self.assertFalse(any(arg.startswith(('-j', '--jobs')) for arg in args))
