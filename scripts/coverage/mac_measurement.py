#!/usr/bin/env python3
"""Recompute complete Mac measurement facts; a threshold1 remains an actual1."""
import argparse
import json
import math
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'scripts/coverage'),str(ROOT/'scripts/coverage/matrix')]
from common import require,artifact,checked_json,save_json,LOCKS,MEMBERS,source_modes
from artifacts import check_artifact,check_sources
from coverage_data import strict_gate,same_measurement
from cargo_gate import cli_threshold
from capture import TRACE0,TRACE1,MAC_GATE
from capture_bundle import export_argv
from measurement_v2 import TARGET_COMMANDS,target_commands,target_execution_order
from plan import COMPILER,captured_sets,original_ignore
from source_scope import workspace_sources
from io_paths import io_operation,IdentityIO
from directory_io import existing_directory

COMMANDS={'rustc','cargo-llvm-cov','metadata','trace0','trace1','mac-gate','json','llvm_cov','llvm_profdata',*TARGET_COMMANDS}


@io_operation
def facts(model,invocation,*,io=None):
    if model['schema']=='coverage-matrix-plan-v3':
        from reviewed_anchor import bind_plan
        model=bind_plan(model,model['anchor']['sha256'],io=io)
    capture=checked_json(model['baseline']['capture'],io=io)
    run=checked_json(capture['run'],io=io);call=checked_json(invocation,io=io)
    root=Path(model['workspace']);commands=run['commands']
    require(run['schema']=='fresh-mac-coverage-run-v1' and run['release_admission'] is False
        and model['compiler']==COMPILER and model['scope']=='workspace/all-features','Mac capture/compiler/scope differs')
    require(call['schema']=='fresh-mac-capture-invocation-v1' and type(call['exit']) is int and call['exit'] in (0,1),'Mac capture process did not complete with a threshold result')
    output=Path(call['measurement_output'])
    require(call['argv'][1:]==['-B',str(root/'scripts/coverage/capture.py'),'--output',str(output)],'Mac capture process argv differs')
    require(model['baseline']['json']['path']==str(output/'coverage.json'),'Mac original JSON is not the exact report output')
    require(run['output']==str(output),'Mac run/invocation output differs')
    for stream in ('stdout','stderr'):check_artifact(call[stream],io=io)
    require(not check_artifact(call['stderr'],io=io).read_bytes(),'unexpected capture process stderr/error')
    require(model['source_snapshot']==run['source_snapshot'] and run['workspace_metadata']==model['workspace_metadata'],'Mac source/metadata binding differs')
    check_artifact(run['cargo_llvm_cov_binary'],io=io)
    require(set(commands)==COMMANDS,'Mac complete command graph missing/extra')
    targets,target_init=target_commands(run,root)
    require(list(commands)[:2]==list(TARGET_COMMANDS),'Mac target initialization is not first')
    target_execution_order(commands)
    snapshot=check_sources(model,model['expected']['source_count'],io=io)
    require(checked_json(run['source_after'],io=io)==snapshot and {n for n in snapshot if n.endswith('Cargo.lock')}==LOCKS,'Mac source/locks changed')
    require(source_modes(root,snapshot,io=io)==checked_json(run['source_modes'],io=io),'Mac source modes changed')
    scope=workspace_sources(model,snapshot,model['workspace_manifests'],io=io)
    require(set(scope['members'])=={str(root/member) for member in MEMBERS},'Mac full member scope differs')
    guard=[str(root/'scripts/maintenance/cargo-guard'),'run','--','cargo']
    expected={'rustc':['rustc','-vV'],'cargo-llvm-cov':['cargo','llvm-cov','--version'],
        **target_init,
        'metadata':guard+['metadata','--locked','--all-features','--no-deps','--format-version','1'],
        'trace0':guard+TRACE0,'trace1':guard+TRACE1,'mac-gate':guard+MAC_GATE,
        'json':guard+['llvm-cov','report','--json','--output-path',str(output/'coverage.json'),'--verbose'],
        **{name:[record['path'],'--version'] for name,record in model['tools'].items()}}
    for name,command in commands.items():
        require(command['argv']==expected[name] and type(command['exit']) is int,'Mac execution argv/exit differs: '+name)
        require(command['exit'] in ((0,1) if name=='mac-gate' else (0,)),'Mac execution failed: '+name)
        for stream in ('stdout','stderr'):check_artifact(command[stream],io=io)
        environment=command['environment']
        if name in TARGET_COMMANDS:
            expected_target=targets['parent_selected'] if name=='target-parent-init' else targets['leaf']
            require(environment['CARGO_TARGET_DIR']==expected_target,'Mac target initializer environment differs')
            continue
        require(environment['CARGO_TARGET_DIR']==targets['leaf'],'Mac measurement target differs')
        require(environment['RUSTFLAGS']=='-D warnings' and environment['RUSTUP_TOOLCHAIN']=='1.100.1'
            and all(environment.get(key) is None for key in ('CARGO_ENCODED_RUSTFLAGS','RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER')),'Mac execution flags differ')
        if name in ('trace0','trace1'):require(environment['KCU_IME_STATE_TRACE']==name[-1],'Mac trace execution missing')
        if name.startswith('llvm_'):require(not check_artifact(command['stderr'],io=io).read_bytes(),'Mac LLVM diagnostics')
    rustc=check_artifact(commands['rustc']['stdout'],io=io).read_text()
    require(all(label+': '+COMPILER[key] in rustc for label,key in [('release','release'),('commit-hash','commit'),('LLVM version','llvm')]),'Mac compiler output differs')
    require('cargo-llvm-cov 0.9.4' in check_artifact(commands['cargo-llvm-cov']['stdout'],io=io).read_text(),'Mac cargo tool differs')
    require(export_argv(commands['json'],io=io)==capture['original_export_argv'],'Mac export invocation differs')
    for name,record in model['tools'].items():
        check_artifact(record,io=io)
        require(check_artifact(commands[name]['stdout'],io=io).read_text()==model['tool_versions'][name]
            and '23.1.5-rust-1.100.1-stable' in model['tool_versions'][name],'Mac official LLVM version differs')
    objects,raws,indexed=captured_sets(capture,model['expected'])
    require(original_ignore(capture,str(root),model['expected'])==model['ignore_filename_regex'],'Mac ignore differs from actual original export')
    for record in objects+raws+indexed:check_artifact(record,io=io)
    for parent in {str(Path(record['path']).parent) for record in raws}:
        require(set(map(str,io.files(parent,'*.profraw')))=={r['path'] for r in raws if str(Path(r['path']).parent)==parent},'Mac raw closure differs')
    repeated=checked_json(capture['reexport'],io=io)
    require(type(repeated['exit']) is int and repeated['exit']==0 and not check_artifact(repeated['stderr'],io=io).read_bytes(),'Mac official reexport failed')
    original=checked_json(model['baseline']['json'],io=io)
    same_measurement(original,checked_json(repeated['stdout'],io=io))
    gate=strict_gate(original);cli=cli_threshold(original,model['ignore_filename_regex'],root,snapshot);status=cli['exit']
    require(not check_artifact(commands['mac-gate']['stderr'],io=io).read_bytes(),'unexpected Mac threshold stderr/error')
    require(commands['mac-gate']['exit']==call['exit']==status,'Mac actual exit/official integer threshold disagree')
    for command in commands.values():
        for stream in ('stdout','stderr'):check_artifact(command[stream],io=io)
    return {'schema':'complete-mac-measurement-v1','run':capture['run'],'invocation':invocation,
        'baseline_json':model['baseline']['json'],'source_snapshot':model['source_snapshot'],
        'source_modes':run['source_modes'],'capture_exit':status,'mac_gate_exit':commands['mac-gate']['exit'],
        'integer_gate':gate,'cli_threshold':cli,'context':call['context'],'measurement_complete':True,'formal_admission':False}


@io_operation
def verify_complete_mac(model,primary,*,io=None):
    capture=checked_json(model['baseline']['capture'],io=io)
    require('measurement' in capture and 'invocation' in capture,'versioned complete Mac measurement receipt missing')
    actual=facts(model,capture['invocation'],io=io)
    require(checked_json(capture['measurement'],io=io)==actual,'Mac complete receipt differs from recomputed evidence')
    if primary is not None:
        context={key:primary[key] for key in ('producer','repository','candidate_head','run_id','run_attempt','job_key')}
        require(actual['context']==context and actual['capture_exit']==primary['expected_capture_exit'],'Mac actual capture/primary attempt context differs: '+repr((actual['context'],context,primary['expected_capture_exit'])))
        from attempt_binding import instant
        call=checked_json(capture['invocation'],io=io);run=checked_json(capture['run'],io=io)
        low,high=instant(primary['capture_started_at']).timestamp(),instant(primary['capture_completed_at']).timestamp()
        for command in run['commands'].values():
            values=[command['started_at'],command['finished_at']]
            require(all(type(v) in (int,float) and math.isfinite(v) for v in values)
                and low<=values[0]<=values[1]<=high,'Mac command is outside exact attempt capture interval')
    return actual


def validate_directory(directory):
    directory=Path(directory);call_record=artifact(directory/'capture-invocation.json')
    call=checked_json(call_record);child=Path(call['measurement_output'])
    require(child==directory/'measurement','Mac driver output root differs')
    model=checked_json(artifact(child/'anchor-candidate-inputs.json'))
    expected=facts(model,call_record)
    original=model['baseline']['capture'];capture=checked_json(original)
    with existing_directory(directory) as target:
        target.write_json('mac-measurement.json',expected)
        bound=dict(capture,original_capture=original,invocation=call_record,measurement=artifact(directory/'mac-measurement.json'))
        target.write_json('measured-capture.json',bound)
        model['baseline']['capture']=artifact(directory/'measured-capture.json')
        target.write_json('anchor-candidate-inputs.json',model)
        verify_complete_mac(model,None)
    return expected


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--input',required=True)
    result=validate_directory(parser.parse_args(argv).input);print(json.dumps(result,sort_keys=True));return 0
if __name__=='__main__':sys.exit(main())
