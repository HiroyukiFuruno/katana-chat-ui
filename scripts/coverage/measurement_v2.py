"""Complete measurements are data, distinct from the unchanged final 100/0 gate."""
import math
from pathlib import Path
from common import require,checked_json,LOCKS,MEMBERS
from artifacts import check_artifact,check_sources
from io_paths import io_operation
from source_scope import workspace_sources
from plan import COMPILER,captured_sets,original_ignore
from coverage_data import same_measurement
from capture_bundle import export_argv

TRACE0=['llvm-cov','--workspace','--all-features','--locked','--no-report']
TRACE1=['llvm-cov','-p','katana-chat-ui-egui','-p','katana-chat-ui-floem','-p','katana-chat-ui-gpui','--lib','--all-features','--locked','--no-report']
COMMANDS={'rustc','cargo-llvm-cov','metadata','trace0','trace1','json','llvm_cov','llvm_profdata'}


@io_operation
def complete_mac(model,*,io=None):
    capture=checked_json(model['baseline']['capture'],io=io);run=checked_json(capture['run'],io=io)
    require(run['schema']=='complete-mac-measurement-v2' and run['compiler']==COMPILER and model['compiler']==COMPILER
        and model['scope']=='workspace/all-features','Mac measurement schema/compiler/scope differs')
    require(set(run['commands'])==COMMANDS,'Mac measurement missing/extra command or quality threshold')
    root=Path(model['workspace']);guard=[run['python'],'-I','-S','-B',str(Path(run['code_root'])/'scripts/coverage/source_guard.py'),'--source',str(root),'--','cargo']
    commands=run['commands']
    expected={'rustc':['rustc','-vV'],'cargo-llvm-cov':['cargo','llvm-cov','--version'],
        'metadata':guard+['metadata','--locked','--all-features','--no-deps','--format-version','1'],
        'trace0':guard+TRACE0,'trace1':guard+TRACE1,
        'json':guard+['llvm-cov','report','--json','--output-path',str(Path(run['output'])/'coverage.json'),'--verbose'],
        **{name:[row['path'],'--version'] for name,row in model['tools'].items()}}
    low,high=run['started_at'],run['finished_at']
    require(all(type(v) in (int,float) and math.isfinite(v) for v in (low,high)) and 0<low<=high,'Mac interval missing')
    for name,record in commands.items():
        require(record['argv']==expected[name] and type(record['exit']) is int and record['exit']==0,'Mac execution/measurement failed')
        for stream in ('stdout','stderr'):check_artifact(record[stream],io=io)
        require(low<=record['started_at']<=record['finished_at']<=high,'Mac command outside measurement interval')
        if name in {'llvm_cov','llvm_profdata'}:require(not check_artifact(record['stderr'],io=io).read_bytes(),'unexpected LLVM diagnostic')
    for name,trace in [('trace0','0'),('trace1','1')]:
        env=commands[name]['environment']
        require(env['KCU_IME_STATE_TRACE']==trace and env['RUSTUP_TOOLCHAIN']=='1.97.1' and env['RUSTFLAGS']=='-D warnings'
            and all(env.get(key) is None for key in ('CARGO_ENCODED_RUSTFLAGS','RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER')),'Mac environment differs')
    rust=check_artifact(commands['rustc']['stdout'],io=io).read_text()
    require(all(label+': '+COMPILER[key] in rust for label,key in [('release','release'),('commit-hash','commit'),('LLVM version','llvm')]),'Mac actual compiler differs')
    require(check_artifact(commands['cargo-llvm-cov']['stdout'],io=io).read_text().strip()=='cargo-llvm-cov 0.9.1','Mac actual coverage tool differs')
    require(model['source_snapshot']==run['source_snapshot'] and run['workspace_metadata']==model['workspace_metadata'],'Mac source/metadata identity differs')
    snapshot=check_sources(model,model['expected']['source_count'],io=io)
    require(checked_json(run['source_after'],io=io)==snapshot and {p for p in snapshot if p.endswith('Cargo.lock')}==LOCKS,'Mac source/all7locks changed')
    from common import source_modes
    require(source_modes(root,snapshot,io=io)==checked_json(run['source_modes'],io=io),'Mac subject modes changed')
    check_artifact(run['cargo_llvm_cov_binary'],io=io)
    scope=workspace_sources(model,snapshot,model['workspace_manifests'],io=io)
    require(set(scope['members'])=={str(root/member) for member in MEMBERS},'Mac all7members differ')
    require(export_argv(commands['json'],io=io)==capture['original_export_argv']
        and original_ignore(capture,str(root),model['expected'])==model['ignore_filename_regex'],'Mac original export/ignore differs')
    objects,raws,indexed=captured_sets(capture,model['expected'])
    freshness=run['raw_freshness'];require(set(freshness)=={r['path'] for r in raws},'Mac full raw freshness closure differs')
    for row in raws:
        record=freshness[row['path']];physical=check_artifact(row,io=io)
        require(set(record)=={'sha256','size','original_mtime_ns'} and record['sha256']==row['sha256']
            and type(record['size']) is int and record['size']==physical.stat().st_size>0
            and type(record['original_mtime_ns']) is int and low*1e9<=record['original_mtime_ns']<=high*1e9,'Mac raw missing/stale/changed')
    for row in objects+indexed:check_artifact(row,io=io)
    repeated=checked_json(capture['reexport'],io=io)
    require(type(repeated['exit']) is int and repeated['exit']==0 and not check_artifact(repeated['stderr'],io=io).read_bytes(),'Mac official reexport failed')
    same_measurement(checked_json(model['baseline']['json'],io=io),checked_json(repeated['stdout'],io=io))
    require(run['quality_admission'] is False,'measurement cannot approve quality')
    return {'measurement_complete':True,'quality_admission':False,'source_snapshot':model['source_snapshot'],
        'base_head':run['base_head'],'objects':len(objects),'raw_profiles':len(raws),'compiler':COMPILER}
