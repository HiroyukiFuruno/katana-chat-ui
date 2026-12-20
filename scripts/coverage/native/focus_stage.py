"""Bind source/driver/binary bytes before the private real-IBus focus run."""
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'scripts/coverage'),str(ROOT/'scripts/coverage/matrix')]
from artifacts import require,checked_json
from directory_io import existing_directory,fresh_directory
from io_paths import canonical_path,safe_components
import os
from io_paths import io_operation
from native_roles import FOCUS_BINARY


@io_operation
def prepare_focus(out,before,image,workspace,*,snapshot_directory=None,code_root=None,io=None):
    out=Path(out);workspace=Path(workspace)
    builds=json.loads((out/'build-results.json').read_text())
    focus=next(r for r in builds if r['role']=='native_focus_contract')
    snapshot=out/'focus-binary/native_focus_contract'
    digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    require({p.name for p in snapshot.parent.iterdir()}=={'native_focus_contract'}
        and snapshot.is_file() and digest(snapshot)==focus['binary_sha256'],'focus binary snapshot differs')
    target=Path(snapshot_directory) if snapshot_directory is not None else workspace/'tmp/coverage-required/native-snapshots'/out.name
    independent,receipt=create_snapshot(snapshot,target,workspace,out,focus['binary_sha256'])
    with existing_directory(out) as directory:directory.write_json('snapshot-receipt.json',receipt)
    snapshot=independent
    modern=code_root is not None
    executing=Path(code_root) if modern else workspace
    names={'binary':(FOCUS_BINARY,snapshot),'compiler-receipt':('/artifacts/rustc-linux.txt',out/'rustc-linux.txt'),
        'build-receipt':('/artifacts/build-results.json',out/'build-results.json'),
        'program':('/workspace/tools/manual-host-floem/examples/native_focus_contract.rs',workspace/'tools/manual-host-floem/examples/native_focus_contract.rs'),
        'consumer-manifest':('/workspace/tools/manual-host-floem/Cargo.toml',workspace/'tools/manual-host-floem/Cargo.toml'),
        'consumer-lock':('/workspace/tools/manual-host-floem/Cargo.lock',workspace/'tools/manual-host-floem/Cargo.lock')}
    for role,name in [('driver','driver.py'),('support','support_probe.py'),('observations','observations.py'),('display','run-display.sh'),
        ('boot','boot-ibus.sh'),('wrapper','run-sealed.sh'),('verify','verify.py')]:
        relative='scripts/coverage/native/focus/'+name
        names[role]=(('/tools/' if modern else '/workspace/')+relative,executing/relative)
        require(before['files'][relative]==digest(workspace/relative),'focus subject driver outside S pin')
        require(digest(executing/relative)==before['files'][relative],'executing T driver closure differs from S code')
    source=io.physical(before['source_snapshot']['path']);raw=source.read_bytes()
    require(hashlib.sha256(raw).hexdigest()==before['source_snapshot']['sha256'],'focus source bytes differ')
    files={role:{'container_path':logical,'sha256':digest(physical)} for role,(logical,physical) in names.items()}
    manifest={'schema':'floem-focus-native-execution-v3' if modern else 'floem-focus-native-execution-v2','source_snapshot':{'container_path':'/artifacts/focus-source.json','sha256':before['source_snapshot']['sha256']},
        'source_count':len(before['files']),'image_id':image,'files':files}
    if modern:manifest['code_origin']={'container_path':'/artifacts/code-origin.json','sha256':digest(out/'code-origin.json')}
    with existing_directory(out) as directory:
        with directory.create_file('focus-source.json',mode=0o644) as stream:stream.write(raw)
        with directory.create_file('focus-execution-manifest.json',mode=0o644) as stream:
            stream.write((json.dumps(manifest,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode())
    return digest(out/'focus-execution-manifest.json'),snapshot.parent


def runtime_argv(image,out,workspace,snapshot,seal,source_sha):
    from native_stages import focus_argv
    return focus_argv(image,str(out),str(workspace),str(snapshot),seal,source_sha)


def create_snapshot(source,target,workspace,writable,expected):
    source=safe_components(canonical_path(source));target=canonical_path(target)
    workspace=safe_components(canonical_path(workspace));writable=safe_components(canonical_path(writable))
    permitted=workspace/'tmp/coverage-required/native-snapshots'
    require(target!=permitted and target.is_relative_to(permitted)
        and not target.is_relative_to(writable) and not writable.is_relative_to(target),'snapshot overlaps writable artifacts')
    require(hashlib.sha256(source.read_bytes()).hexdigest()==expected,'snapshot input changed')
    initial=source.stat();identity=[initial.st_dev,initial.st_ino]
    with fresh_directory(workspace,target) as directory:
        os.fchmod(directory.fd,0o755)
        with directory.create_file('native_focus_contract',mode=0o555) as stream:
            stream.write(source.read_bytes());stream.flush();os.fchmod(stream.fileno(),0o555)
        saved=directory.path/'native_focus_contract'
        require(not saved.samefile(source),'snapshot aliases writable binary')
        final=source.stat();require([final.st_dev,final.st_ino]==identity and hashlib.sha256(source.read_bytes()).hexdigest()==expected,'snapshot input changed during copy')
        receipt={'schema':'native-independent-snapshot-v1','source_path':str(source),'snapshot_path':str(saved),
            'source_inode':identity,'snapshot_inode':[saved.stat().st_dev,saved.stat().st_ino],
            'binary_sha256':expected,'size':saved.stat().st_size,'mode':'100755'}
        verify_snapshot(receipt,writable)
        return saved,receipt


def verify_snapshot(receipt,writable):
    source=safe_components(canonical_path(receipt['source_path']));saved=safe_components(canonical_path(receipt['snapshot_path']))
    writable=safe_components(canonical_path(writable))
    require(not saved.is_relative_to(writable) and not writable.is_relative_to(saved.parent)
        and not saved.samefile(source),'snapshot writable alias/overlap')
    current=saved.stat();require([current.st_dev,current.st_ino]==receipt['snapshot_inode']
        and [source.stat().st_dev,source.stat().st_ino]==receipt['source_inode']
        and current.st_size==receipt['size'] and current.st_mode&0o777==0o555
        and hashlib.sha256(saved.read_bytes()).hexdigest()==receipt['binary_sha256'],'independent snapshot changed')
