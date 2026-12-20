"""Target scope and ownership tests."""

import os
import subprocess

from test_cargo_guard_support import CargoGuardFixture, EXPECTED_CACHEDIR_TAG, GUARD


class CargoGuardTargetTests(CargoGuardFixture):
    def test_target_scope_rejects_outside_and_symlink(self) -> None:
        previous = os.environ.get("CARGO_TARGET_DIR")
        try:
            os.environ["CARGO_TARGET_DIR"] = str(self.fixture.parent / "outside-target")
            with self.assertRaises(ValueError):
                GUARD.target_paths(self.fixture)
        finally:
            if previous is None:
                os.environ.pop("CARGO_TARGET_DIR", None)
            else:
                os.environ["CARGO_TARGET_DIR"] = previous
        symlink = self.fixture / "symlink-target"
        symlink.symlink_to(self.fixture / "target")
        os.environ["CARGO_TARGET_DIR"] = str(symlink)
        with self.assertRaises(ValueError):
            GUARD.target_paths(self.fixture)
        os.environ.pop("CARGO_TARGET_DIR", None)

    def test_target_scope_rejects_source_and_missing_tag(self) -> None:
        self.assertEqual(EXPECTED_CACHEDIR_TAG, GUARD.CACHEDIR_TAG)
        with self.assertRaises(ValueError):
            GUARD.validate_targets(self.fixture, [self.fixture / "crates" / "demo" / "src"])
        untagged = self.fixture / "untagged-target"
        untagged.mkdir(exist_ok=True)
        with self.assertRaises(ValueError):
            GUARD.validate_targets(self.fixture, [untagged])
        incomplete = self.fixture / "incomplete-target"
        incomplete.mkdir(exist_ok=True)
        (incomplete / "CACHEDIR.TAG").write_bytes(EXPECTED_CACHEDIR_TAG[:-1].encode("ascii"))
        with self.assertRaises(ValueError):
            GUARD.validate_targets(self.fixture, [incomplete])
        invalid = self.fixture / "invalid-tag-target"
        invalid.mkdir(exist_ok=True)
        (invalid / "CACHEDIR.TAG").write_bytes((EXPECTED_CACHEDIR_TAG[:-1] + "0").encode("ascii"))
        with self.assertRaises(ValueError):
            GUARD.validate_targets(self.fixture, [invalid])

    def test_rejects_tracked_file_inside_owned_target(self) -> None:
        target = self._tagged_target("tracked-target")
        tracked = target / "Cargo.toml"
        tracked.write_text("[package]\nname = \"tracked\"\n", encoding="utf-8")
        subprocess.run(["git", "--literal-pathspecs", "-C", str(self.fixture), "add", "-f", "--", str(tracked.relative_to(self.fixture))], cwd=self.fixture, env=self.git_env, check=True)
        with self.assertRaises(ValueError):
            GUARD.validate_targets(self.fixture, [target])

    def test_rejects_nonignored_untracked_file_inside_owned_target(self) -> None:
        target = self._tagged_target("nonignored-target")
        (target / ".gitignore").write_text("CACHEDIR.TAG\n", encoding="utf-8")
        (target / "Cargo.toml").write_text("[package]\nname = \"untracked\"\n", encoding="utf-8")
        (target / "src").mkdir()
        (target / "src" / "lib.rs").write_text("pub fn fixture() {}\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            GUARD.validate_targets(self.fixture, [target])

    def test_accepts_ignored_default_and_nested_generated_packages(self) -> None:
        default = self._tagged_target("target")
        nested = self._tagged_target("tools/generated/target")
        for target in (default, nested):
            (target / "Cargo.toml").write_text("[package]\nname = \"generated\"\n", encoding="utf-8")
            (target / "src").mkdir(exist_ok=True)
            (target / "src" / "lib.rs").write_text("pub fn generated() {}\n", encoding="utf-8")
        self.assertEqual([default, nested], GUARD.validate_targets(self.fixture, [default, nested]))

    def test_rejects_source_file_under_tagged_crate_ancestor(self) -> None:
        crate = self._tagged_target("crates/demo")
        source = crate / "src" / "lib.rs"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("pub fn source() {}\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            GUARD.validate_targets(self.fixture, [crate])

    def test_rejects_tracked_file_in_metacharacter_directory_literally(self) -> None:
        target = self._tagged_target("cache[1]")
        (target / ".gitignore").write_text("CACHEDIR.TAG\n", encoding="utf-8")
        tracked = target / "Cargo.toml"
        tracked.write_text("[package]\nname = \"literal\"\n", encoding="utf-8")
        subprocess.run(["git", "--literal-pathspecs", "-C", str(self.fixture), "add", "-f", "--", str(tracked.relative_to(self.fixture))], cwd=self.fixture, env=self.git_env, check=True)
        with self.assertRaises(ValueError):
            GUARD.validate_targets(self.fixture, [target])
