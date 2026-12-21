"""Pure UNIT fixture for the matrix wrapper and its Docker lifecycle."""
import json
from pathlib import Path
import shutil
import subprocess

SOURCE_ROOT = Path(__file__).resolve().parents[3]
COPIES = (
    "scripts/screenshot/linux/run-matrix.sh",
    "scripts/screenshot/linux/matrix.py",
    "scripts/maintenance/init-cargo-target.py", "scripts/maintenance/cargo-guard.py",
    "scripts/maintenance/cargo_guard_arguments.py", "scripts/maintenance/cargo_guard_git.py",
    "scripts/maintenance/cargo_guard_leases.py", "scripts/maintenance/cargo_guard_metadata.py",
    "scripts/maintenance/cargo_guard_targets.py", "scripts/verification/matrix_run.py",
    "scripts/verification/matrix_export.py", "scripts/verification/durable.py",
    "scripts/verification/matrix_cache.py",
    "scripts/verification/records.py", "scripts/verification/processes.py",
    "scripts/verification/plans.py", "scripts/coverage/common.py",
    "scripts/coverage/native_roles.py", "scripts/coverage/native_stages.py",
    "scripts/coverage/native/volumes.py", "scripts/coverage/matrix/artifacts.py",
    "scripts/coverage/matrix/io_paths.py", "scripts/coverage/native/floem-surface.json",
)
LOCKS = (
    "Cargo.lock", "scripts/screenshot/Cargo.lock", "tools/e2e-host-app/Cargo.lock",
    "tools/host-support/Cargo.lock", "tools/manual-host-egui/Cargo.lock",
    "tools/manual-host-floem/Cargo.lock", "tools/manual-host-gpui/Cargo.lock",
)


def _copy(root, relative):
    source, destination = SOURCE_ROOT / relative, root / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def _write_source_contract(root):
    for lock in LOCKS:
        path = root / lock
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# UNIT locked graph\n", encoding="utf-8")
        path.with_suffix(".toml").write_text("[package]\nname = 'unit'\nversion = '0.0.0'\n", encoding="utf-8")
    (root / "scripts/coverage/native/floem-surface.json").write_text("{}\n", encoding="utf-8")


def _write_discovery(root):
    path = root / "scripts/screenshot/linux/test_matrix_fixture.py"
    path.write_text("import unittest\n\nclass MatrixFixture(unittest.TestCase):\n    def test_routing_fixture(self):\n        self.assertTrue(True)\n", encoding="utf-8")


def configure(root):
    for relative in COPIES:
        _copy(root, relative)
    _write_source_contract(root)
    _write_discovery(root)
    (root / ".gitignore").write_text("target/\ntmp/\nbuild-cache/\nselected-target/\nexplicit-output/\nbin/\ndocker-sentinel*\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.email", "unit@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.name", "UNIT"], check=True)
    subprocess.run(["git", "-C", str(root), "add", "."], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-qm", "unit source snapshot"], check=True)
    log, state = root / "docker-sentinel.log", root / "docker-sentinel-state.json"
    bin_dir = root / "bin"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text(DOCKER_SENTINEL, encoding="utf-8")
    (bin_dir / "docker").chmod(0o755)
    return bin_dir, log, state


DOCKER_SENTINEL = r'''#!/usr/bin/env python3
import json, os, shutil, sys
from pathlib import Path
root = Path(__file__).resolve().parents[1]
log = Path(os.environ["DOCKER_SENTINEL_LOG"])
state_path = Path(os.environ["DOCKER_SENTINEL_STATE"])
state = json.loads(state_path.read_text()) if state_path.exists() else {"volumes": {}}
argv = sys.argv[1:]
with log.open("a", encoding="utf-8") as stream:
    stream.write(json.dumps(argv) + "\n")
def volume_arg():
    return next(value for value in argv if value.startswith("type=volume,src=")).split(",")[1].split("=", 1)[1]
def save():
    state_path.write_text(json.dumps(state), encoding="utf-8")
if argv[:2] == ["image", "inspect"]:
    print(json.dumps([{"Id": "sha256:" + "1" * 64, "Os": "linux", "Architecture": "arm64"}]))
elif argv[:1] == ["build"]:
    pass
elif argv[:2] == ["volume", "ls"]:
    print("\n".join(state["volumes"]))
elif argv[:2] == ["volume", "create"]:
    name = argv[-1]; path = root / "fake-volumes" / name; path.mkdir(parents=True, exist_ok=True)
    state["volumes"][name] = {"path": str(path), "label": argv[argv.index("--label") + 1]}; save(); print(name)
elif argv[:2] == ["volume", "inspect"]:
    name = argv[2]; row = state["volumes"][name]; key, value = row["label"].split("=", 1)
    print(json.dumps([{"Name": name, "Driver": "local", "Scope": "local", "Options": {}, "Labels": {key: value}}]))
elif argv[:1] == ["ps"]:
    pass
elif argv[:2] == ["volume", "rm"]:
    name = argv[2]; shutil.rmtree(state["volumes"].pop(name)["path"]); save(); print(name)
elif any(value.endswith("run-checks.sh") for value in argv):
    mode = argv[-1]; target = Path(state["volumes"][volume_arg()]["path"])
    names = ["kcu-storybook"] if mode == "storybook-smoke" else ["manual-host-egui", "manual-host-floem", "manual-host-gpui", "kcu-storybook"]
    for name in names:
        path = target / "release" / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(b"\x7fELFUNIT"); path.chmod(0o755)
elif any(value.endswith("matrix_export.py") for value in argv):
    sys.path.insert(0, str(root))
    from scripts.verification.matrix_export import export
    target = Path(state["volumes"][volume_arg()]["path"])
    output_mount = next(value for value in argv if "dst=/artifacts" in value).split(",")[1].split("=", 1)[1]
    destination = Path(output_mount) / argv[argv.index("--output") + 1].split("/artifacts/", 1)[1]
    export(target, destination, argv[argv.index("--mode") + 1], "--partial" in argv)
else:
    raise SystemExit("unexpected docker sentinel command: " + " ".join(argv))
'''
