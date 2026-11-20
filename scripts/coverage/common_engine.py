"""One official all-source engine for dirty quality, clean pre-push and CI data."""
from pathlib import Path
from common import require,checked_json,snapshot,source_modes,head,save_json,artifact,PRODUCERS,threshold
from artifacts import check_sources
from reviewed_anchor import load_anchor,COPIED_FIELDS
from plan import validate,COMPILER,captured_sets
from source_scope import workspace_sources
from required_policy import required_scope
from measurement_v2 import complete_mac
from cohort_origin import verify_origin
from execution_authority import CodeAuthority,GitAuthority
from io_paths import io_operation,IdentityIO
from directory_io import Directory
from collector import collect
from coverage_data import strict_gate
from tool_authority import installed_tools,ToolAuthority


@io_operation
def prepare_plan(anchor_record,native_record,output,*,directory,io=None):
    anchor=load_anchor(anchor_record,anchor_record['sha256'],io=io)
    capture=checked_json(anchor['baseline']['capture'],io=io)
    objects,raws,indexed=captured_sets(capture,anchor['expected'])
    baseline={'id':PRODUCERS[0],'kind':'baseline','objects':objects,'profiles':raws,'auxiliary_profiles':indexed,
        'profile_roots':sorted({str(Path(row['path']).parent) for row in raws}),
        'source_snapshot_sha256':anchor['source_snapshot']['sha256'],'compiler':COMPILER,'evidence':anchor['baseline']['capture']}
    native=checked_json(native_record,io=io)
    plan={name:anchor[name] for name in COPIED_FIELDS}
    plan.update(schema='coverage-matrix-plan-v3',anchor=anchor_record,expected_producers=list(PRODUCERS),producers=[baseline,native])
    validate(plan,anchor_record['sha256'],io=io)
    require(isinstance(directory,Directory) and directory.path==io.physical(output).parent,'plan output directory capability differs')
    directory.write_json(Path(output).name,plan);directory.verify()
    return plan,artifact(output,io=io)


@io_operation
def gate(plan,plan_record,source_root,code_root,output,*,context=None,require_clean=False,tools=None,io=None):
    threshold();source_root=Path(source_root);code_root=Path(code_root)
    anchor=load_anchor(plan['anchor'],plan['anchor']['sha256'],io=io)
    hashes=check_sources(plan,anchor['expected']['source_count'],io=io)
    scope=workspace_sources(plan,hashes,anchor['workspace_manifests'],io=io);required_scope(plan,hashes,scope)
    complete=complete_mac(anchor,io=io);capture=checked_json(plan['baseline']['capture'],io=io)
    run=checked_json(capture['run'],io=io);modes=checked_json(run['source_modes'],io=io)
    require(snapshot(source_root,io=IdentityIO())==hashes and source_modes(source_root,hashes,io=IdentityIO())==modes,
        'actual Git source S differs from artifact measurement')
    actual_head=head(source_root,io=IdentityIO())
    require(actual_head==run['base_head'],'actual source HEAD differs from fresh Mac measurement')
    authority=GitAuthority(source_root,actual_head);code=CodeAuthority(code_root,hashes,modes)
    if context is not None:
        require(context['source_head']==actual_head,'CI measurement/source commit differs');require_clean=True
    bound=authority.bind(hashes,modes) if require_clean else {'context':'worktree-quality','base_head':actual_head,'candidate_head':None}
    native=plan['producers'][1];manifest=checked_json(native['evidence'][0],io=io)
    links={Path(row['path']).name:row for row in manifest['evidence']}
    require('code-origin.json' in links and 'execution-source.json' in links,'new common chain requires separate T/S execution evidence')
    verify_origin(checked_json(links['code-origin.json'],io=io),hashes,modes,plan['source_snapshot'],context)
    for name in ('source-before.json','source-after.json'):
        require(checked_json(links[name],io=io)['git_head']==actual_head,'native measurement is from an old HEAD')
    execution=checked_json(links['execution-source.json'],io=io)
    require(execution['base_head']==actual_head and execution['source_snapshot']==plan['source_snapshot'],'native source/HEAD execution binding differs')
    if require_clean:
        proof=execution['binding']
        require(execution['candidate_head']==proof['candidate_head']==actual_head and proof['tree']==bound['tree']
            and proof['paths']==len(hashes) and proof['all_candidate_blobs_sha256_match'] is True
            and proof['all_modes_match'] is True,'clean native actual Git/blob/mode binding missing')
    paths=checked_json(links['execution-paths.json'],io=io)
    require(paths['schema']=='native-execution-paths-v2','new chain refuses legacy combined code/source mode')
    validate(plan,plan['anchor']['sha256'],io=io)
    executors=installed_tools() if tools is None else tools
    require(isinstance(executors,ToolAuthority),'own-job installed LLVM executor capability required')
    measured=collect(plan,output,plan_record,plan['anchor']['sha256'],io=io,trusted_code=code,git_authority=authority,tool_authority=executors)
    final=strict_gate(checked_json(measured['official_json'],io=io))
    require(all(measured[name]==value for name,value in final.items()),'common/collector official integer JSON differs')
    status=0 if final['admission'] else 1
    require(type(measured['exit']) is int and measured['exit']==status,'common official exit differs')
    require(snapshot(source_root,io=IdentityIO())==hashes and source_modes(source_root,hashes,io=IdentityIO())==modes
        and head(source_root,io=IdentityIO())==actual_head,'actual source S changed during collection')
    if require_clean:require(authority.bind(hashes,modes)==bound,'clean committed source changed')
    require(complete_mac(anchor,io=io)==complete,'Mac measurement changed during official collection')
    validate(plan,plan['anchor']['sha256'],io=io);code.verify();authority.verify();executors.verify()
    if hasattr(io,'verify_pin'):io.verify_pin()
    receipt={'schema':'coverage-common-result-v1','source_snapshot':plan['source_snapshot'],'source_binding':bound,
        'cohort_context':context,'executor_tools':executors.records,'executor_compiler':getattr(executors,'compiler_observation',None),'official_json':measured['official_json'],
        'collector_result':artifact(output/'result.json',io=io),'exit':status,'release_admission':False,**final}
    save_json(output/'common-result.json',receipt,io=io);return receipt,status
