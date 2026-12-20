"""Pure exact Docker recipes shared by native creation and primary revalidation."""
from pathlib import PurePosixPath
import re
from artifacts import require
from native_roles import FOCUS_BINARY
from common import LOCKS


def execution_paths(workspace,output,cohort,code_root=None):
    require(isinstance(cohort,str) and re.fullmatch('[1-9][0-9]*-[1-9][0-9]*',cohort),'native execution cohort differs')
    for value in (workspace,output):
        path=PurePosixPath(value)
        require(path.is_absolute() and str(path)==value and '..' not in path.parts and ',' not in value and '\\' not in value,'native physical mount path differs')
    result={'schema':'native-execution-paths-v1','workspace':workspace,'output':output,'cohort':cohort,
        'snapshot':workspace+'/tmp/coverage-required/native-snapshots/'+cohort,
        'target_volume':'kcu-native4-'+cohort+'-target','cargo_volume':'kcu-native4-'+cohort+'-cargo'}
    if code_root is not None:
        code=PurePosixPath(code_root)
        require(code.is_absolute() and str(code)==code_root and '..' not in code.parts and ',' not in code_root and '\\' not in code_root
            and not code.is_relative_to(output),'executing code root is inside writable artifacts')
        result.update(schema='native-execution-paths-v2',code_root=code_root)
    return result


def profile_mounts(out):
    # 共有ファイルの更新時刻はホスト側の時計になるため、プロセスと同じ時計で記録する。
    return ['--tmpfs','/artifacts/native-profiles:rw,noexec,nodev,nosuid,uid=10002,gid=10002,size=32m',
            '--mount','type=bind,src='+out+'/native-profiles,dst=/published-profiles']


def focus_argv(image,out,workspace,snapshot,seal,source_sha,code_root=None):
    command=['docker','run','--rm','--pull','never','--network','none','--read-only','--init','--cpus','2','--memory','3g','--pids-limit','256',
        '--user','10002:10002','--mount','type=bind,src='+workspace+',dst=/workspace,readonly',
        '--mount','type=bind,src='+out+',dst=/artifacts',
        *profile_mounts(out),
        '--mount','type=bind,src='+snapshot+',dst='+str(PurePosixPath(FOCUS_BINARY).parent)+',readonly',
        '--tmpfs','/tmp:rw,nosuid,nodev,mode=1777','--tmpfs','/home/kcu-coverage:rw,nosuid,nodev,uid=10002,gid=10002',
        '--entrypoint','/usr/bin/env',image,'-i','PATH=/usr/local/bin:/usr/bin:/bin','HOME=/home/kcu-coverage',
        'LANG=C.UTF-8','LC_ALL=C.UTF-8','XMODIFIERS=@im=ibus','GTK_IM_MODULE=ibus','QT_IM_MODULE=ibus',
        'KCU_PRIVATE_FOCUS_PROBE=1','KCU_IME_DRIVER=/workspace/scripts/coverage/native/focus/driver.py',
        'KCU_NATIVE_IMAGE_ID='+image,'KCU_NATIVE_SOURCE_SHA256='+source_sha,'FOCUS_EXECUTION_MANIFEST_SHA256='+seal,
        'LLVM_PROFILE_FILE=/artifacts/native-profiles/focus-%p-%m.profraw','PYTHONDONTWRITEBYTECODE=1',
        'bash','-c',"set -eu\nldd "+FOCUS_BINARY+" > /artifacts/focus-abi.stdout 2> /artifacts/focus-abi.stderr\ntest ! -s /artifacts/focus-abi.stderr\nif grep -F 'not found' /artifacts/focus-abi.stdout; then exit 2; fi\nexec bash /workspace/scripts/coverage/native/focus/run-sealed.sh"]
    if code_root is not None:
        image_index=command.index(image)
        command[image_index:image_index]=['--mount','type=bind,src='+code_root+'/scripts,dst=/tools/scripts,readonly']
        command=[value.replace('/workspace/scripts/','/tools/scripts/') for value in command]
        index=command.index('bash')
        command[index:index]=['KCU_COVERAGE_SUBJECT_ROOT=/workspace','KCU_COVERAGE_CODE_ROOT=/tools']
    return command


def stage_argv(stage,paths,image,canonical_workspace,canonical_cargo,*,seal=None,source_sha=None):
    require(paths==execution_paths(paths['workspace'],paths['output'],paths['cohort'],paths.get('code_root')),'native execution path fields differ')
    require(stage in {'init','fetch','build','probe','focus','export','recover'},'unknown native stage')
    if stage=='focus':
        require(isinstance(seal,str) and re.fullmatch('[0-9a-f]{64}',seal)
            and isinstance(source_sha,str) and re.fullmatch('[0-9a-f]{64}',source_sha),'focus source/seal absent')
        return focus_argv(image,paths['output'],paths['workspace'],paths['snapshot'],seal,source_sha,paths.get('code_root'))
    if stage=='init':
        return ['docker','run','--rm','--pull','never','--network','none','--cpus','2','--memory','1g','--pids-limit','64',
            '--user','0','--mount','type=volume,src='+paths['target_volume']+',dst=/cov-target',
            '--mount','type=volume,src='+paths['cargo_volume']+',dst=/cov-cargo',image,'chown','-R','10002:10002','/cov-target','/cov-cargo']
    readonly=',readonly' if stage in {'probe','export','recover'} else ''
    volumes=['--mount','type=volume,src='+paths['target_volume']+',dst=/cov-target'+readonly,
        '--mount','type=volume,src='+paths['cargo_volume']+',dst=/cov-cargo'+readonly]
    shared=['--env','KCU_COVERAGE_CANONICAL_WORKSPACE='+canonical_workspace,'--env','KCU_COVERAGE_CANONICAL_CARGO='+canonical_cargo,
        '--env','KCU_NATIVE_IMAGE_ID='+image,'--mount','type=bind,src='+paths['workspace']+',dst=/workspace,readonly',
        '--mount','type=bind,src='+paths['output']+',dst=/artifacts']
    if stage=='probe':
        shared+=profile_mounts(paths['output'])
    if stage=='build':
        shared+=['--env','CARGO_BUILD_JOBS=3']
    if 'code_root' in paths:
        shared+=['--env','KCU_COVERAGE_SUBJECT_ROOT=/workspace','--env','KCU_COVERAGE_CODE_ROOT=/tools',
            '--mount','type=bind,src='+paths['code_root']+'/scripts,dst=/tools/scripts,readonly']
    tails={'fetch':['bash','/workspace/scripts/coverage/native/fetch.sh'],'build':['bash','/workspace/scripts/coverage/native/build.sh'],
        'probe':['bash','/workspace/scripts/screenshot/linux/run-xvfb.sh','python3','/workspace/scripts/coverage/native/probe.py'],
        'export':['python3','/workspace/scripts/coverage/native/export.py'],
        'recover':['python3','/workspace/scripts/coverage/native/recover.py']}
    if 'code_root' in paths:tails={key:[value.replace('/workspace/scripts/','/tools/scripts/') for value in values] for key,values in tails.items()}
    memory,pids={'fetch':('2g','256'),'build':('4g','512'),'probe':('3g','256'),'export':('3g','256'),'recover':('2g','128')}[stage]
    return ['docker','run','--rm','--pull','never','--network','bridge' if stage=='fetch' else 'none','--cpus','3' if stage=='build' else '2',
        '--memory',memory,'--pids-limit',pids,'--user','10002:10002',*volumes,*shared,image,*tails[stage]]


FETCH_MANIFESTS=tuple(str(PurePosixPath(lock).with_name('Cargo.toml')) for lock in sorted(LOCKS))
FETCH_SCRIPT='scripts/coverage/native/fetch.sh'


def fetch_script():
    commands=['cargo fetch --locked --manifest-path /workspace/'+manifest for manifest in FETCH_MANIFESTS]
    return '#!/usr/bin/env bash\nset -euo pipefail\nexport CARGO_NET_OFFLINE=false\n'+'\n'.join(commands)+'\n'
