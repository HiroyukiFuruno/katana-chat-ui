"""Build exact native bin/test/example roles and retain primary Cargo evidence."""
import hashlib
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import time
CODE_ROOT=Path(__file__).resolve().parents[3]
ROOT=Path(os.environ.get('KCU_COVERAGE_SUBJECT_ROOT',str(CODE_ROOT)))
sys.path[:0]=[str(CODE_ROOT/'scripts/coverage'),str(CODE_ROOT/'scripts/coverage/matrix')]
from native_roles import ROLE_NAMES,RECHECK_ROLES,spec,role_sources,build_argv,metadata_argv,select_artifact,validate_metadata,validate_build_roles
from artifacts import require
OUT=Path('/artifacts')

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def requested_roles():
    return RECHECK_ROLES if os.environ.get('KCU_RECHECK_ADMISSION') == '1' else ROLE_NAMES


def validate_recheck_roles(records):
    require([record['role'] for record in records] == list(RECHECK_ROLES), 'recheck roles differ')
    for record in records:
        row = spec(record['role'])
        require(record['kind'] == row['probe'] and record['argv'] == build_argv(record['role'])
            and type(record['exit']) is int and record['exit'] == 0, 'recheck role build differs')


def main():
    keys=('CARGO_TARGET_DIR','CARGO_INCREMENTAL','CARGO_BUILD_JOBS','RUSTFLAGS','CARGO_ENCODED_RUSTFLAGS',
        'RUSTC_WRAPPER','LLVM_PROFILE_FILE','__CARGO_LLVM_COV_RUSTC_WRAPPER_CRATE_NAMES',
        '__CARGO_LLVM_COV_RUSTC_WRAPPER_RUSTFLAGS')
    environment={key:os.environ.get(key) for key in keys}
    (OUT/'build-environment.json').write_text(json.dumps(environment,indent=2))
    records=[]
    for role in requested_roles():
        row=spec(role);argv=build_argv(role);started=time.time()
        log=OUT/(role+'-build.jsonl')
        with log.open('x') as stdout,(OUT/(role+'-build.stderr')).open('x') as stderr:
            result=subprocess.run(argv,stdout=stdout,stderr=stderr,check=False)
        record={'role':role,'kind':row['probe'],'argv':argv,'exit':result.returncode,
            'started_at':started,'finished_at':time.time()};records.append(record)
        (OUT/'build-results.json').write_text(json.dumps(records,indent=2))
        require(type(result.returncode) is int and result.returncode==0,'native role build failed')
        selected=select_artifact([json.loads(line) for line in log.read_text().splitlines()],role)
        binary=Path(selected['executable']);metadata=OUT/(role+'-metadata.json');meta_argv=metadata_argv(role)
        with metadata.open('x') as output:subprocess.run(meta_argv,stdout=output,check=True)
        validate_metadata(json.loads(metadata.read_text()),role)
        record.update(binary=str(binary),binary_sha256=sha(binary),cargo_artifact=selected,
            cargo_jsonl_sha256=sha(log),metadata_argv=meta_argv,metadata_sha256=sha(metadata),
            source_sha256=sha(ROOT/row['source']),manifest_sha256=sha(ROOT/row['manifest']),
            source_files={name:sha(ROOT/name) for name in role_sources(role)})
        (OUT/'build-results.json').write_text(json.dumps(records,indent=2))
        with (OUT/(role+'-binary-identity.txt')).open('x') as output:
            subprocess.run(['readelf','-n','-S',str(binary)],stdout=output,check=True)
    if os.environ.get('KCU_RECHECK_ADMISSION') == '1':
        validate_recheck_roles(records)
    else:
        validate_build_roles(records)
    focus=next(r for r in records if r['role']=='native_focus_contract')
    snapshot=OUT/'focus-binary';snapshot.mkdir();saved=snapshot/'native_focus_contract'
    shutil.copy2(focus['binary'],saved)
    require(sha(saved)==focus['binary_sha256'],'focus readonly snapshot differs from instrumented build')

if __name__=='__main__':main()
