"""Read Cargo configuration and select optional registry cache settings."""
import os
from pathlib import Path
import platform
import shutil
import sys
import tomllib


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
