"""Materialize exact pinned flat records into explicit canonical prefix roots.

The original plan/anchor/source/object/profile bytes are never rewritten.
This staging receipt does not authorize collection or formal admission.
"""
import hashlib
import os
from pathlib import Path
import stat
import unicodedata
from common import require,sha256
from directory_io import fresh_directory
from io_paths import canonical_path,safe_components
from safe_bundle import member_name
from restore_review import merged_files
from ci_paths import BoundPaths
from safe_output import fresh_output


def validate_roots(roots):
    require(isinstance(roots,list) and roots and roots==sorted(set(roots)),'canonical roots must be unique ordered explicit prefixes')
    paths=[canonical_path(root) for root in roots]
    for root in paths:
        require(root!=Path('/') and unicodedata.normalize('NFC',str(root))==str(root),'unsafe canonical root')
    require(len({str(root).casefold() for root in paths})==len(paths),'canonical root case alias')
    for index,left in enumerate(paths):
        for right in paths[index+1:]:
            require(not left.is_relative_to(right) and not right.is_relative_to(left)
                    and not Path(str(left).casefold()).is_relative_to(str(right).casefold())
                    and not Path(str(right).casefold()).is_relative_to(str(left).casefold()),'nested/case-aliased canonical roots forbidden')
    return paths


def assigned(files,roots):
    paths=validate_roots(roots);result={str(root):{} for root in paths};folded=set()
    for canonical,record in files.items():
        path=canonical_path(canonical)
        require(unicodedata.normalize('NFC',canonical)==canonical and canonical.casefold() not in folded,'canonical file alias')
        folded.add(canonical.casefold())
        matches=[root for root in paths if path.is_relative_to(root)]
        require(len(matches)==1 and path!=matches[0],'omitted/ambiguous canonical prefix')
        relative=str(path.relative_to(matches[0]));member_name(relative)
        result[str(matches[0])][relative]=record
    require(all(result.values()),'extra unused canonical prefix')
    for records in result.values():
        names=set(records)
        for name in records:
            require(not any(str(parent) in names for parent in Path(name).parents if str(parent)!='.'),'file/directory prefix collision')
    return result


def _copy_record(directory,name,record):
    source=safe_components(canonical_path(record['physical']))
    with source.open('rb') as incoming,directory.create_file(name) as output:
        before=os.fstat(incoming.fileno());digest=hashlib.sha256();size=0
        require(stat.S_ISREG(before.st_mode) and before.st_size==record['size']
                and ('100755' if before.st_mode&0o100 else '100644')==record['mode'],'flat input type/mode/size differs')
        while block:=incoming.read(1024*1024):
            size+=len(block);require(size<=record['size'],'flat input expanded');digest.update(block);output.write(block)
        require(size==record['size'] and digest.hexdigest()==record['sha256'],'flat input SHA differs')
        after=os.fstat(incoming.fileno())
        safe_components(source)
        current=source.stat()
        require((before.st_dev,before.st_ino,before.st_size,before.st_mode)==(after.st_dev,after.st_ino,after.st_size,after.st_mode)
                and (current.st_dev,current.st_ino)==(before.st_dev,before.st_ino)
                and sha256(source)==record['sha256'],'flat input changed during copy')
        os.fchmod(output.fileno(),0o755 if record['mode']=='100755' else 0o644)


def _tree(directory,records):
    leaves={};groups={};folded={}
    for relative,record in records.items():
        first,*tail=relative.split('/')
        prior=folded.setdefault(first.casefold(),first);require(prior==first,'physical component case alias')
        if tail:groups.setdefault(first,{})['/'.join(tail)]=record
        else:leaves[first]=record
    require(not set(leaves)&set(groups),'physical file/directory collision')
    for name,record in sorted(leaves.items()):_copy_record(directory,name,record)
    for name,group in sorted(groups.items()):
        with directory.child(name) as child:_tree(child,group)


def verify_materialized(files,roots,bindings):
    io=BoundPaths(roots,bindings);observed=set()
    expected_dirs=set()
    for canonical,record in files.items():
        path=io.physical(canonical)
        require(path.is_file() and sha256(path)==record['sha256'] and path.stat().st_size==record['size']
                and ('100755' if path.stat().st_mode&0o100 else '100644')==record['mode'],'materialized identity differs')
        root=next(Path(actual) for actual in bindings.values() if path.is_relative_to(actual))
        for parent in path.parents:
            if parent == root:
                break
            expected_dirs.add(parent)
    for actual in bindings.values():
        for path in Path(actual).rglob('*'):
            safe_components(path)
            if path.is_dir():require(path in expected_dirs,'extra materialized directory')
            else:
                require(path.is_file(),'special materialized file')
                observed.add(str(io.canonical(path)))
    require(observed==set(files),'materialized file closure differs')
    return io


def materialize(restored,binding,output,workspace):
    staging=Path(binding['staging_root']);files=merged_files(restored,staging)
    groups=assigned(files,binding['canonical_roots'])
    out=fresh_output(output,[workspace/'tmp/coverage-required/materialized'],[staging,*[Path(r['physical']) for r in files.values()]])
    with fresh_directory(workspace,out) as directory:
        bindings={}
        with directory.child('roots') as physical_roots:
            for index,(canonical,records) in enumerate(sorted(groups.items())):
                with physical_roots.child(str(index).zfill(8)) as root:
                    _tree(root,records);bindings[canonical]=str(root.path)
        verify_materialized(files,binding['canonical_roots'],bindings)
        require(merged_files(restored,staging)==files,'flat inputs changed during materialization')
        document={'schema':'coverage-canonical-io-v1','canonical_roots':binding['canonical_roots'],'bindings':bindings}
        directory.write_json('bindings.json',document)
        result={'schema':'coverage-materialized-inputs-v1','candidate_head':binding['candidate_head'],
            'comment_body_sha256':binding['comment_body_sha256'],'external_pins':binding['external_pins'],
            'bindings_path':str(out/'bindings.json'),'bindings_sha256':sha256(out/'bindings.json'),
            'canonical_roots':binding['canonical_roots'],'files':files,'formal_admission':False,'live_accepted':False}
        directory.write_json('materialized.json',result)
        return result
