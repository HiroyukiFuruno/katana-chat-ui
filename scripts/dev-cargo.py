#!/usr/bin/env python3
"""Run a disposable local Cargo check or test with bounded registry reuse."""
import os
from pathlib import Path
import platform
import runpy
import shutil
import signal
import time
import subprocess
import sys
import tempfile
import tomllib


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "."
EXPLICIT = {"RUSTC_WRAPPER", "RUSTC_WORKSPACE_WRAPPER", "CARGO_BUILD_RUSTC_WRAPPER",
            "CARGO_BUILD_RUSTC_WORKSPACE_WRAPPER", "CARGO_BUILD_TARGET"}


def has_config(cwd, home):
    for directory in [home, *(path / ".cargo" for path in (cwd, *cwd.parents))]:
        for name in ("config", "config.toml"):
            file = directory / name
            if file.is_file():
                config = tomllib.loads(file.read_text(encoding="utf-8"))
                if "include" in config or {"rustc-wrapper", "rustc-workspace-wrapper",
                                          "build-dir", "target-dir"} & config.get("build", {}).keys():
                    return True
    return False


def cache_settings(cwd, env):
    if (env.get("WORKSPACE_RUST_CACHE", "1") != "1" or EXPLICIT.intersection(env)
            or any(key.startswith("SCCACHE_") for key in env)):
        return {}
    cargo_home = Path(env.get("CARGO_HOME", Path.home() / ".cargo")).expanduser().resolve()
    if has_config(cwd, cargo_home):
        return {}
    binary = shutil.which("sccache")
    if not binary:
        print("sccache unavailable; running Cargo directly", file=sys.stderr)
        return {}
    cache = Path.home() / ".cache" / "katana" / f"sccache-{sys.platform}-{platform.machine()}"
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    return {
        "RUSTC_WRAPPER": str(Path(__file__).with_name("rust-registry-wrapper.sh").resolve()),
        "WORKSPACE_REGISTRY_SRC": str(cargo_home / "registry/src"),
        "WORKSPACE_SCCACHE": binary,
        "SCCACHE_SERVER_UDS": str(cache / "server.sock"),
        "SCCACHE_CONF": os.devnull,
        "SCCACHE_DIR": str(cache / "objects"),
        "SCCACHE_CACHE_SIZE": "4G",
    }


def process_table(ps):
    output = subprocess.check_output(
        [ps, "-A", "-o", "pid=,ppid=,pgid=,stat=,lstart="], text=True,
        env={**os.environ, "LC_ALL": "C"}, timeout=10,
    )
    table = {}
    for line in output.splitlines():
        pid, parent, group, state, started = line.split(None, 4)
        if not state.startswith("Z"):
            table[int(pid)] = (int(parent), int(group), started.strip())
    if os.getpid() not in table:
        raise RuntimeError("Cannot verify process groups")
    return table


def live_group(group, table):
    return any(pgid == group for _, pgid, _ in table.values())


def descendants(table, group, previous):
    # 再親化の前に別セッションの子も記録し、PIDが再利用された場合は追跡しない。
    children = {}
    pending = []
    for pid, (parent, pgid, started) in table.items():
        children.setdefault(parent, []).append(pid)
        if pgid == group or previous.get(pid) == started:
            pending.append(pid)
    found = {}
    while pending:
        pid = pending.pop()
        if pid not in found:
            found[pid] = table[pid][2]
            pending.extend(children.get(pid, ()))
    return found


def wait_for_build(child, ps, interrupted):
    tracked = {}
    sent = 0
    verified = True
    while True:
        status = child.poll()
        if status is None and sent == len(interrupted):
            try:
                child.wait(timeout=0.1)
            except subprocess.TimeoutExpired:
                pass
            continue
        try:
            table = process_table(ps)
            tracked = descendants(table, child.pid, tracked)
            group_alive = live_group(child.pid, table)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            print(f"Cannot verify Cargo descendants: {error}", file=sys.stderr)
            verified = False
            if status is not None:
                break
            group_alive = True
        if group_alive:
            while sent < len(interrupted):
                try:
                    os.killpg(child.pid, interrupted[sent])
                except ProcessLookupError:
                    pass
                sent += 1
        if status is not None and not tracked:
            break
        time.sleep(0.05)
    return status, verified


def run_isolated(command, cwd, env):
    # 直接子が先に終了しても、検査と回収を終えるまで清掃を排他する。
    guard = runpy.run_path(str(ROOT / "scripts/maintenance/cargo-guard.py"))
    with guard["guard_lock"](ROOT, cleanup=False) as lock:
        if lock is None:
            raise RuntimeError("could not acquire the Cargo build lock")
        return run_locked(command, cwd, env, lock.fileno())


def run_locked(command, cwd, env, lock_fd):
    ps, lsof = shutil.which("ps"), shutil.which("lsof")
    if not ps or not lsof:
        raise SystemExit("dev-cargo requires ps and lsof for temporary output cleanup")
    interrupted = []

    def record(number, _frame):
        interrupted.append(number)

    handlers = {n: signal.signal(n, record) for n in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    try:
        directory = Path(tempfile.mkdtemp(prefix="dev-cargo-")).resolve()
        entry = directory.stat()
        env.update(CARGO_TARGET_DIR=str(directory), CARGO_BUILD_TARGET_DIR=str(directory),
                   CARGO_BUILD_BUILD_DIR=str(directory))
        # 子が setsid 後にファイルを開き直す場合も、継承した書き込み端が閉じるまで待つ。
        reader, writer = os.pipe()
        with os.fdopen(reader, "rb") as lease:
            try:
                child = subprocess.Popen(command, cwd=cwd, env=env, start_new_session=True,
                                         pass_fds=(writer, lock_fd))
            except OSError:
                directory.rmdir()
                raise
            finally:
                os.close(writer)
            status, verified = wait_for_build(child, ps, interrupted)
            while lease.read(4096):
                pass
        if interrupted:
            status = 128 + interrupted[0]
        elif status < 0:
            status = 128 - status
        if not verified:
            print(f"Unverified temporary target retained: {directory}", file=sys.stderr)
            return status or 1
        current = directory.lstat()
        if (current.st_dev, current.st_ino) != (entry.st_dev, entry.st_ino):
            raise RuntimeError(f"Temporary target changed: {directory}")
        check = subprocess.run([lsof, "-t", "+D", str(directory)], capture_output=True)
        if check.returncode != 1 or check.stdout or check.stderr:
            print(f"Temporary target still in use or unverified: {directory}", file=sys.stderr)
            return status or 1
        shutil.rmtree(directory)
        return status
    finally:
        for number, handler in handlers.items():
            signal.signal(number, handler)



def run(cwd, args):
    if not args or args[0] not in ("check", "test", "clippy", "build"):
        raise SystemExit("usage: python3 scripts/dev-cargo.py {check,test,clippy,build} [options]")
    flags = args[:args.index("--")] if "--" in args else args
    excluded = {"--release", "-r", "--profile", "--target", "--config", "--manifest-path",
                "--target-dir", "--no-run", "--artifact-dir", "--out-dir", "-C"}
    if any(arg.split("=", 1)[0] in excluded for arg in flags):
        raise SystemExit("Use the regular Cargo command for custom outputs or release builds")
    env = os.environ.copy()
    if "CI" in env or any(key in env for key in ("CARGO_TARGET_DIR", "CARGO_BUILD_TARGET_DIR",
                                                 "CARGO_BUILD_BUILD_DIR")):
        raise SystemExit("Use the regular Cargo command for CI or a preconfigured build directory")
    env.update(cache_settings(cwd, env))
    return run_isolated(["cargo", args[0], "--locked", *args[1:]], cwd, env)


if __name__ == "__main__":
    sys.exit(run(PACKAGE, sys.argv[1:]))
