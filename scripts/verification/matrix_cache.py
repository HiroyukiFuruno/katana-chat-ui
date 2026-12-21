"""信頼済みの手元のLinux画像検査だけでレジストリのコンパイル結果を共有する。"""
import os
from pathlib import Path
import stat

from .records import digest

ARCHIVE_SHA = 'cacd62d3ca19167f6ab9a0aeb571bef7b1da368ef008817f3f40074ffa5aceb0'
VOLUME = 'katana-rust-deps-v1-aarch64-0'
DISABLE = ('CI', 'GITHUB_EVENT_NAME', 'GITHUB_ACTIONS', 'RUSTC_WRAPPER', 'RUSTC_WORKSPACE_WRAPPER')


def archive():
    if os.getenv('KCU_TRUSTED_LOCAL_CACHE') != '1' or any(k in os.environ for k in DISABLE):
        return None
    value = os.getenv('KCU_SCCACHE_ARCHIVE')
    if not value:
        return None
    path = Path(value)
    if (not path.is_absolute() or path.resolve(strict=True) != path or ',' in value
            or not stat.S_ISREG(path.lstat().st_mode) or digest(path) != ARCHIVE_SHA):
        raise ValueError('expected pinned sccache 0.22.0 Linux aarch64 archive')
    return path


def fetch_argv(root, image, paths):
    # 取得処理にはオブジェクト領域も一時targetも渡さない。
    return ['docker', 'run', '--rm', '--init', '--pull', 'never', '--platform', 'linux/arm64',
            '--cpus', '3', '--memory', '2g', '--pids-limit', '256',
            '--mount', f'type=bind,src={root},dst=/workspace,readonly',
            '--mount', 'type=volume,src='+paths['cargo_volume']+',dst=/usr/local/cargo/registry',
            '--workdir', '/workspace', image, 'bash', 'scripts/coverage/native/fetch.sh']


def options(path):
    return ['--pull', 'never', '--network', 'none', '--env', 'CARGO_NET_OFFLINE=true',
            '--mount', f'type=volume,src={VOLUME},dst=/var/cache/katana-rust',
            '--mount', f'type=bind,src={path},dst=/tmp/sccache.tar.gz,readonly',
            '--env', 'KCU_ARCHIVE_SHA='+ARCHIVE_SHA]
