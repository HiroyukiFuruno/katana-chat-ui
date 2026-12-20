## Local Rust dependency cache

From the checkout, run `python3 scripts/dev-cargo.py test` (Python 3.11+, POSIX with ps and lsof).
This uses `Cargo.toml` with the checked-in lockfile. You can also run
`check`, `clippy`, or a disposable `build`. Each invocation owns a new
temporary target and removes it on normal exit, including test failure.
Keep reports outside it. Use ordinary Cargo to retain a binary, set a
target directory, collect coverage, or run CI and release checks.

Install sccache 0.21 or newer to reuse compatible registry libraries across
projects. Local and path crates still go to rustc. The 4 GiB disk cache
under `~/.cache/katana/sccache-<os>-<arch>` is shared per host platform.
Existing wrapper settings take precedence. Without sccache, or with
`WORKSPACE_RUST_CACHE=0`, the temporary build runs without this cache.
Run `python3 scripts/test_dev_cargo.py` and `just repository-maintenance-check` to check the lifecycle.

The launcher holds the shared build lock through final cleanup. Before
forwarding an interruption to the Cargo process group it records descendants
by PID and start time, including processes in other sessions. Cleanup waits
for those processes and for the last inherited pipe writer to close. The
launcher checks open files with `lsof` and retains an unverifiable target.
Concurrent guarded cleanup returns 3 until the build lock is released.

Keep the inherited descriptors open in workers that outlive their parent.
A fully detached worker that closes them and becomes orphaned before the
process snapshot cannot be tracked reliably. For such jobs use ordinary
Cargo with an explicit persistent target. A long-lived service that keeps
the descriptors open will delay cleanup until it releases them.

The 4 GiB limit is shared per host OS and architecture. Tests started
from the same 2,014 cached files (1,876.45 MiB) on macOS arm64. Two
fresh-target katana-acp-client library test builds kept all initial files
at 2, 4 and 8 GiB. Two KDV V8 contract checks evicted 86 initial files
at 2 GiB and none at 4 GiB. Both KDV runs recorded the same cumulative
hit count at either limit. 4 GiB was the smallest limit verified to
retain the initial set across both workloads. Recheck evictions and
recompilations after workload or toolchain changes.
