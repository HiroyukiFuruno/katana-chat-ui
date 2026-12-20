"""Keep complete release gates and their original order explicit."""
import math
import shutil

KINDS = ('release-verify', 'release-verify-macos', 'release-verify-native-linux-aarch64',
         'release-check', 'release-check-macos')


def commands(kind, version):
    if kind not in KINDS:
        raise ValueError('unknown complete verification entrypoint')
    return [['just', 'VERSION=' + version, '_' + kind]]


def capacity(root, value):
    floor = float(value)
    if not math.isfinite(floor) or floor < 0:
        raise ValueError('invalid verification free-space floor')
    free = shutil.disk_usage(root).free
    if free < floor * 1024 ** 3:
        raise OSError(f'verification free-space floor not met before next phase: {free} bytes available, {floor} GiB required')
    return {'free_bytes': free, 'floor_gib': floor}
