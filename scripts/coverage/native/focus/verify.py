"""Verify the source-bound instrumented example and actual execution roles."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[4]
sys.path[:0]=[str(ROOT/'scripts/coverage'),str(ROOT/'scripts/coverage/matrix')]
from artifacts import require
from native_roles import FOCUS_BINARY
from common import LOCKS
PROPOSAL=ROOT/'scripts/coverage/native/focus'
EXPECTED_PATHS={
    'binary':Path(FOCUS_BINARY),'compiler-receipt':Path('/artifacts/rustc-linux.txt'),
    'build-receipt':Path('/artifacts/build-results.json'),'driver':PROPOSAL/'driver.py',
    'support':PROPOSAL/'support_probe.py','observations':PROPOSAL/'observations.py','display':PROPOSAL/'run-display.sh',
    'boot':PROPOSAL/'boot-ibus.sh','wrapper':PROPOSAL/'run-sealed.sh','verify':PROPOSAL/'verify.py',
    'program':Path('/workspace/tools/manual-host-floem/examples/native_focus_contract.rs'),
    'consumer-manifest':Path('/workspace/tools/manual-host-floem/Cargo.toml'),
    'consumer-lock':Path('/workspace/tools/manual-host-floem/Cargo.lock'),
}
MANIFEST=Path('/artifacts/focus-execution-manifest.json')


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def unique(pairs):
    result={}
    for key,value in pairs:
        require(key not in result,'duplicate focus JSON key');result[key]=value
    return result


def checked(record):
    require(set(record)=={'container_path','sha256'},'focus record fields differ')
    path=Path(record['container_path'])
    require(path.is_absolute() and '..' not in path.parts and path.is_file()
        and not path.is_symlink() and not any(p.is_symlink() for p in path.parents),'focus record path differs')
    require(digest(path)==record['sha256'],'focus record SHA changed')
    return path


def verify(path,external):
    path=Path(path);require(path==MANIFEST and not path.is_symlink() and digest(path)==external,'focus external manifest differs')
    raw=path.read_bytes();data=json.loads(raw,object_pairs_hook=unique)
    require(set(data)==({'schema','source_snapshot','source_count','image_id','files','code_origin'} if str(ROOT)=='/tools' else {'schema','source_snapshot','source_count','image_id','files'})
        and data['schema']==('floem-focus-native-execution-v3' if str(ROOT)=='/tools' else 'floem-focus-native-execution-v2'),'focus execution schema differs')
    require(data['image_id']==os.environ['KCU_NATIVE_IMAGE_ID'],'focus image binding differs')
    if str(ROOT)=='/tools':
        origin=json.loads(checked(data['code_origin']).read_bytes(),object_pairs_hook=unique)
        require(origin['schema']=='coverage-executing-code-v1','focus code origin schema differs')
        for name,row in origin['scripts'].items():
            actual=checked({'container_path':str(Path('/tools')/name),'sha256':row['sha256']})
            require(row['mode']==('100755' if actual.stat().st_mode&0o100 else '100644'),'focus T filemode differs')
    require(set(data['files'])==set(EXPECTED_PATHS),'exact focus execution roles required')
    for name,record in data['files'].items():
        require(record['container_path']==str(EXPECTED_PATHS[name]),'focus role path differs from actual use');checked(record)
    source=data['source_snapshot']
    require(source['container_path']=='/artifacts/focus-source.json' and source['sha256']==os.environ['KCU_NATIVE_SOURCE_SHA256'],'focus source pin differs')
    snapshot=json.loads(checked(source).read_bytes(),object_pairs_hook=unique)
    require(type(data['source_count']) is int and len(snapshot)==data['source_count']
        and {n for n in snapshot if n.endswith('Cargo.lock')}==LOCKS,'focus full source/locks differ')
    require('tools/manual-host-floem/examples/native_focus_contract.rs' in snapshot,'unversioned focus consumer forbidden')
    if str(ROOT)=='/tools':
        from cohort_origin import origin_shape
        from common import source_modes
        require(origin['source_snapshot']['sha256']==source['sha256'],'focus T/S source record differs')
        origin_shape(origin,snapshot,source_modes(Path('/workspace'),snapshot),origin['source_snapshot'])
    for name,sha in snapshot.items():
        rel=Path(name);require(not rel.is_absolute() and '..' not in rel.parts,'focus source traversal')
        checked({'container_path':str(Path('/workspace')/rel),'sha256':sha})
    require(not (PROPOSAL/'__pycache__').exists() and path.read_bytes()==raw,'focus code cache/manifest changed')
    return {'verified':True,'external_manifest_sha256':external,'source_count':len(snapshot),'locks':7}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--manifest',required=True);parser.add_argument('--sha256',required=True)
    args=parser.parse_args();print(json.dumps(verify(args.manifest,args.sha256)))
