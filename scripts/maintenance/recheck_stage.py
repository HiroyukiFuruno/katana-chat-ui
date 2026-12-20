"""Stage argument and build proof helpers."""
from native.build import validate_recheck_roles
from native_roles import role_sources
from native_stages import stage_argv
from common import require

def admission_argv(stage, paths, image, workspace, canonical_cargo, cargo_volume=None):
    argv = stage_argv(stage, paths, image, str(workspace), canonical_cargo)
    argv[argv.index(image):argv.index(image)] = ['--env', 'KCU_RECHECK_ADMISSION=1']
    if cargo_volume is not None:
        argv = [value.replace(paths['cargo_volume'], cargo_volume) for value in argv]
    return argv

def require_current_builds(builds, source_hashes):
    validate_recheck_roles(builds)
    for build in builds:
        expected = {name: source_hashes[name] for name in role_sources(build['role'])}
        require(build.get('source_files') == expected, 'recheck build source SHA differs')

def probe_after_current_builds(builds, source_hashes, invoke):
    require_current_builds(builds, source_hashes)
    return invoke()
