#!/usr/bin/env python3
"""No-report Mac measurement; exit zero states completeness, never 100% quality."""
import argparse
import os
import shutil
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'scripts/coverage'),str(ROOT/'scripts/coverage/matrix')]
from common import MEMBERS,require,snapshot,source_modes,head,artifact,save_json,checked_json,command,successful
from capture import environment,compiler,prepare_targets
from capture_bundle import bundle,export_argv
from measurement_v2 import TRACE0,TRACE1,complete_mac
from plan import COMPILER
from reviewed_anchor import integer_totals
from safe_output import fresh_output
from directory_io import fresh_directory


def measure(source,out):
    require(sys.platform=='darwin','Mac measurement requires Darwin')
    source=Path(source);out=fresh_output(out,[source/'tmp/coverage-required'],[source/'scripts',source/'crates',source/'.git'])
    with fresh_directory(source,out):pass
    started=time.time()
    target,targets=prepare_targets(source,out,[source/'scripts',source/'crates',source/'.git'])
    before=snapshot(source);modes=source_modes(source,before);base=head(source)
    save_json(out/'source-before.json',before);save_json(out/'source-modes.json',modes)
    env=environment(target);records=dict(targets['commands']);records.update(compiler(source,out,env));guard=[sys.executable,'-I','-S','-B',str(ROOT/'scripts/coverage/source_guard.py'),'--source',str(source),'--','cargo']
    records['metadata']=command(source,out,'metadata',guard+['metadata','--locked','--all-features','--no-deps','--format-version','1'],env)
    successful(records['metadata'])
    for name,flags,trace in [('trace0',TRACE0,'0'),('trace1',TRACE1,'1')]:
        records[name]=command(source,out,name,guard+flags,dict(env,KCU_IME_STATE_TRACE=trace));successful(records[name])
    records['json']=command(source,out,'json',guard+['llvm-cov','report','--json','--output-path',str(out/'coverage.json'),'--verbose'],env)
    successful(records['json']);argv=export_argv(records['json']);cov=Path(argv[0])
    tools={'llvm_cov':artifact(cov),'llvm_profdata':artifact(cov.with_name('llvm-profdata'))};versions={}
    for name,row in tools.items():
        records[name]=command(source,out,name,[row['path'],'--version'],env);successful(records[name],diagnostics=True)
        versions[name]=Path(records[name]['stdout']['path']).read_text()
        require('23.1.5-rust-1.100.1-stable' in versions[name],'Mac LLVM version differs')
    after=snapshot(source);save_json(out/'source-after.json',after)
    require(before==after and modes==source_modes(source,before) and base==head(source),'Mac source/HEAD/modes changed')
    run={'schema':'complete-mac-measurement-v2','compiler':COMPILER,'output':str(out),'base_head':base,
        'canonical_cargo':str(Path(os.environ.get('CARGO_HOME',str(Path.home()/'.cargo'))).resolve()),
        'code_root':str(ROOT),'python':sys.executable,'cargo_llvm_cov_binary':artifact(Path(shutil.which('cargo-llvm-cov')).resolve()),
        'source_snapshot':artifact(out/'source-before.json'),'source_after':artifact(out/'source-after.json'),
        'source_modes':artifact(out/'source-modes.json'),'workspace_metadata':records['metadata']['stdout'],
        'commands':records,'targets':targets,'started_at':started,'finished_at':time.time(),'quality_admission':False,'raw_freshness':{}}
    # 元bundleのrun参照を保ち、最終runは全rawを保存してから別fileへ固定する。
    save_json(out/'measurement-run-input.json',run)
    captured,data=bundle(source,out,target,records['json'],out/'coverage.json',out/'source-before.json',out/'measurement-run-input.json')
    original=checked_json(captured)
    run['raw_freshness']={row['saved']:{'sha256':row['sha256'],'size':Path(row['original']).stat().st_size,
        'original_mtime_ns':Path(row['original']).stat().st_mtime_ns} for row in original['files'] if row['saved'].endswith('.profraw')}
    run['finished_at']=time.time();save_json(out/'measurement-run.json',run)
    capture=dict(original,run=artifact(out/'measurement-run.json'),original_capture=captured)
    save_json(out/'measurement-capture.json',capture)
    model={'schema':'coverage-matrix-anchor-v1','scope':'workspace/all-features','workspace':str(source),
        'workspace_manifest':artifact(source/'Cargo.toml'),'workspace_manifests':[artifact(source/member/'Cargo.toml') for member in sorted(MEMBERS)],
        'workspace_metadata':records['metadata']['stdout'],'source_snapshot':run['source_snapshot'],
        'baseline':{'capture':artifact(out/'measurement-capture.json'),'json':artifact(out/'coverage.json')},
        'compiler':COMPILER,'tools':tools,'tool_versions':versions,'ignore_filename_regex':argv[-1],
        'evidence':[artifact(out/'measurement-run.json')],
        'expected':{'source_count':len(before),'objects':original['objects'],'raw_profiles':original['raw_profiles'],'auxiliary_profiles':1,
            'files':len(data['files']),'function_records':len(data['functions']),'totals':integer_totals(data)}}
    complete=complete_mac(model);save_json(out/'measurement-complete.json',complete)
    model['review_evidence']=artifact(out/'measurement-complete.json')
    save_json(out/'anchor.json',model)
    save_json(out/'anchor-candidate-inputs.json',model)
    require(before==snapshot(source) and modes==source_modes(source,before) and base==head(source),'Mac source changed after official reexport')
    return artifact(out/'anchor.json')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--source',required=True);parser.add_argument('--output',required=True)
    args=parser.parse_args(argv);print(measure(Path(args.source),Path(args.output)));return 0

if __name__=='__main__':sys.exit(main())
