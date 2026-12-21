"""Collect completed producers bound to the same workflow run."""
from pathlib import Path
from common import require,artifact,save_json,checked_json,sha256
from chain_context import coherent
from chain_artifacts import packet,materialize_data
from common_engine import prepare_plan,gate
from package_bundle import stage_catalog
from restore_review import merged_files
from io_paths import IdentityIO
from directory_io import fresh_directory


def aggregate(restored,context,source,code_root,output,*,attempts=None):
    source=Path(source);code_root=Path(code_root);output=Path(output)
    mac=packet(restored['mac'],'mac');native=packet(restored['native'],'native')
    for role,data in [('mac-workspace-all-features',mac),('native',native)]:
        attempt=context['run_attempt'] if attempts is None else attempts[role]
        require(type(attempt) is int and 0 < attempt <= context['run_attempt'],'invalid producer attempt')
        coherent(data['context'],dict(context,run_attempt=attempt))
    require(mac['context']['run_attempt']<=native['context']['run_attempt'],'native predates Mac data')
    for key in ('workspace','source_snapshot','source_modes','anchor'):
        require(mac[key]==native[key],'producer cohort identity differs: '+key)
    require(set(native['canonical_roots'])<=set(mac['canonical_roots']),'native introduced an unbound canonical data prefix')
    io,binding_record,files=materialize_data(restored,mac['canonical_roots'],output/'materialized',source.parent)
    canonical=Path(mac['workspace']);tag=str(context['run_id'])+'-'+str(context['run_attempt'])
    plan_path=canonical/'tmp/coverage-required/common-plans'/tag/'plan.json'
    with fresh_directory(io.physical(canonical),io.physical(plan_path.parent)) as directory:
        plan,plan_record=prepare_plan(mac['anchor'],native['producer'],plan_path,directory=directory,io=io)
    result,status=gate(plan,plan_record,source,code_root,canonical/'tmp/coverage-required/common'/tag,context=context,io=io)
    summary={'schema':'coverage-chain-summary-v1','context':context,'canonical_roots':mac['canonical_roots'],
        'workspace':str(canonical),'source_snapshot':mac['source_snapshot'],'source_modes':mac['source_modes'],
        'plan':plan_record,'result':artifact(canonical/'tmp/coverage-required/common'/tag/'common-result.json',io=io),
        'inputs':{name:restored[name]['manifest_sha256'] for name in ('mac','native')}}
    summary_path=canonical/'tmp/coverage-required/common'/tag/'chain-summary.json';save_json(summary_path,summary,io=io)
    catalog={name:{'path':name,'sha256':row['sha256'],'mode':row['mode']} for name,row in files.items()}
    for root in (plan_path.parent,canonical/'tmp/coverage-required/common'/tag):
        for name in io.files(root,'*'):
            actual=io.physical(name)
            if actual.is_file():catalog[str(name)]=dict(artifact(name,io=io),mode='100755' if actual.stat().st_mode&0o100 else '100644')
    bundle=output/'bundle'
    transport={'schema':'coverage-common-result-context-v1','producer':'coverage','repository':context['repository'],
        'candidate_head':context['source_head'],'run_id':context['run_id'],'run_attempt':context['run_attempt'],
        'job_key':'coverage','source_snapshot_sha256':mac['source_snapshot']['sha256']}
    packaged=stage_catalog(list(catalog.values()),transport,bundle,output,[io.physical(summary_path)],io=io,trusted_root=source.parent)
    packaged.update(bundle_directory=str(bundle),source_sha256=mac['source_snapshot']['sha256'],source_head=context['source_head'])
    return packaged,status,summary
