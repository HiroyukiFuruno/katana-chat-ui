"""Producer data catalogs and immutable canonical prefix identities."""
from pathlib import Path
from common import require,artifact,save_json,checked_json,source_modes
from io_paths import io_operation
from package_bundle import producer_catalog,stage_catalog
from prefix_materialize import validate_roots,assigned
from execution_authority import file_identity
from github_binding import REPOSITORY


def roots_for(names,workspace):
    roots=[Path(workspace)]
    for name in sorted(names):
        path=Path(name)
        if any(path.is_relative_to(root) for root in roots):continue
        candidate=path.parent
        require(candidate!=Path('/'),'transport requires a specific non-root prefix')
        require(not any(root.is_relative_to(candidate) for root in roots),'external data aliases source prefix')
        roots=[root for root in roots if not root.is_relative_to(candidate)]+[candidate]
    result=sorted(map(str,roots));validate_roots(result);return result


@io_operation
def package(phase,directory,workspace,bundle_output,context,anchor_record,producer_record,origin_record,binding,*,io=None):
    directory=Path(directory);workspace=Path(workspace)
    role='mac-workspace-all-features' if phase=='mac' else 'native'
    catalog,source_sha,base=producer_catalog(role,directory,workspace,io=io)
    anchor=checked_json(anchor_record,io=io)
    require(anchor['source_snapshot']['sha256']==source_sha and base==binding['base_head'],'producer source/head differs')
    roots=roots_for([row['path'] for row in catalog],workspace)
    packet={'schema':'coverage-cohort-packet-v1','phase':phase,'context':context,'workspace':str(workspace),
        'canonical_roots':roots,'source_snapshot':anchor['source_snapshot'],
        'source_modes':artifact(directory/'source-modes.json',io=io) if phase=='mac' else binding['source_modes'],
        'anchor':anchor_record,'producer':producer_record,'code_origin':origin_record,'source_binding':binding}
    save_json(directory/'cohort.json',packet,io=io)
    catalog.append(dict(artifact(directory/'cohort.json',io=io),mode='100644'))
    # nativeにはMacの参照先を別artifactへ明示保持し、元JSONを再書換えしない。
    assigned({r['path']:r for r in catalog},roots)
    transport={'producer':role,'repository':context['repository'] if context else REPOSITORY,
        'candidate_head':base,'run_id':context['run_id'] if context else 1,
        'run_attempt':context['run_attempt'] if context else 1,'job_key':role,'source_snapshot_sha256':source_sha}
    if context is None:return packet,catalog,None
    result=stage_catalog(catalog,transport,bundle_output,io.physical(workspace/'tmp/coverage-required/bundles'),
        [io.physical(directory)],io=io,trusted_root=io.physical(workspace))
    result.update(bundle_directory=str(bundle_output),source_sha256=source_sha,source_head=base)
    return packet,catalog,result
