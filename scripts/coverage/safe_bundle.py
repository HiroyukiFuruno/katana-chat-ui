"""Bounded, manifest-pinned ZIP staging; never extract archive paths into a checkout."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import unicodedata
import zipfile
from common import require,sha256
from io_paths import canonical_path, safe_components
from safe_output import fresh_output
from directory_io import fresh_directory
from bundle_archive import Limits, unique_json, sha_stream, member_name, preflight

CONTEXT_FIELDS = {'producer','repository','candidate_head','run_id','run_attempt','job_key','source_snapshot_sha256'}




LIMITS = Limits()










def validate_context(context):
    from common import PRODUCERS
    from github_binding import REPOSITORY
    aggregate=isinstance(context,dict) and context.get('schema')=='coverage-common-result-context-v1'
    require(isinstance(context,dict) and set(context)==(CONTEXT_FIELDS|{'schema'} if aggregate else CONTEXT_FIELDS),'incomplete bundle context')
    roles={'coverage'} if aggregate else set(PRODUCERS)
    require(context['producer'] in roles and context['job_key']==context['producer']
            and context['repository']==REPOSITORY,'bundle repository/producer differs')
    require(isinstance(context['candidate_head'],str) and re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}',context['candidate_head']),
            'bundle candidate HEAD absent')
    require(all(type(context[name]) is int and context[name]>0 for name in ('run_id','run_attempt')),'bundle run/attempt absent')
    require(isinstance(context['source_snapshot_sha256'],str) and re.fullmatch(r'[0-9a-f]{64}',context['source_snapshot_sha256']),
            'bundle source snapshot pin absent')


def validate_manifest(raw, expected_sha, context, names, limits):
    require(len(raw)<=limits.manifest and hashlib.sha256(raw).hexdigest()==expected_sha,'bundle manifest SHA/size differs')
    value=unique_json(raw)
    require(set(value)=={'schema','context','files'} and value['schema']=='coverage-producer-bundle-v1','bad bundle schema')
    validate_context(context)
    validate_context(value['context'])
    require(value['context']==context,'bundle producer/source/run/attempt context differs')
    files=value['files'];require(isinstance(files,list) and files,'empty bundle catalog')
    paths,canonical,canonical_fold=set(),set(),set()
    for record in files:
        require(set(record)=={'canonical','archive_path','sha256','size','mode'},'bad bundle file record')
        logical=str(canonical_path(record['canonical']))
        require(unicodedata.normalize('NFC',logical)==logical and logical not in canonical
                and logical.casefold() not in canonical_fold,'canonical bundle path alias')
        path=record['archive_path']
        require(isinstance(path,str) and re.fullmatch(r'payload/[0-9]{8}',path),'bundle payload path differs')
        require(path not in paths and path in names and not names[path].is_dir(),'missing/duplicate bundle payload')
        require(isinstance(record['sha256'],str) and re.fullmatch(r'[0-9a-f]{64}',record['sha256']),'bundle file SHA absent')
        require(type(record['size']) is int and 0 <= record['size'] <= limits.file
                and names[path].file_size==record['size'],'bundle payload size differs')
        require(record['mode'] in ('100644','100755'),'unsupported bundle file mode')
        paths.add(path);canonical.add(logical);canonical_fold.add(logical.casefold())
    require(any(record['sha256']==context['source_snapshot_sha256'] for record in files),'reviewed source snapshot absent from bundle')
    require(set(names)==paths|{'bundle.json'}|({'payload'} if 'payload' in names else set()),'extra/omitted ZIP members')
    return value


def restore_bundle(path, expected_sha, manifest_sha, context, destination, allowed_root, *, limits=LIMITS,parent_directory=None):
    path=safe_components(Path(path).absolute())
    out=fresh_output(destination,[allowed_root],[path])
    require(path.is_file() and path.stat().st_size <= limits.archive,'archive absent/size limit')
    if parent_directory is not None:
        require(parent_directory.path==Path(allowed_root) and out.parent==parent_directory.path,
                'staging directory capability differs')
        creation=parent_directory.child(out.name)
    else:
        creation=fresh_directory(allowed_root,out)
    with path.open('rb') as source:
        before=os.fstat(source.fileno())
        require(stat.S_ISREG(before.st_mode) and sha_stream(source)==expected_sha,'archive SHA differs')
        with zipfile.ZipFile(source) as archive:
            names=preflight(archive,limits)
            require('bundle.json' in names and not names['bundle.json'].is_dir()
                    and names['bundle.json'].file_size<=limits.manifest,'bundle manifest absent/too large')
            raw=archive.read(names['bundle.json'])
            manifest=validate_manifest(raw,manifest_sha,context,names,limits)
            with creation as directory:
                restored={};expanded=len(raw)
                with directory.child('payload') as payload:
                    for record in manifest['files']:
                        basename=record['archive_path'].split('/')[1]
                        digest=hashlib.sha256();size=0
                        with payload.create_file(basename) as output,archive.open(names[record['archive_path']]) as incoming:
                            while block:=incoming.read(1024*1024):
                                size+=len(block);expanded+=len(block)
                                require(size<=record['size'] and expanded<=limits.expanded,'actual ZIP expansion limit')
                                output.write(block);digest.update(block)
                            require(size==record['size'] and digest.hexdigest()==record['sha256'],'restored payload SHA/size differs')
                            os.fchmod(output.fileno(),0o755 if record['mode']=='100755' else 0o644)
                        restored[record['canonical']]={'physical':str(out/record['archive_path']),
                            'sha256':record['sha256'],'mode':record['mode'],'size':size}
                with directory.create_file('bundle.json') as output:output.write(raw)
                safe_components(path)
                require((path.stat().st_dev,path.stat().st_ino)==(before.st_dev,before.st_ino)
                        and sha_stream(source)==expected_sha,'archive replaced/changed during restore')
                return {'schema':'coverage-restored-bundle-v1','context':dict(context),'archive_sha256':expected_sha,
                        'manifest_sha256':manifest_sha,'files':restored,'formal_admission':False}


def verify_staging(directory,manifest_sha,context,archive_sha,*,limits=LIMITS):
    root=safe_components(Path(directory).absolute())
    require(root.is_dir(),'restored directory absent')
    manifest_path=safe_components(root/'bundle.json')
    require(manifest_path.is_file() and manifest_path.stat().st_size<=limits.manifest,'staged manifest size limit')
    raw=manifest_path.read_bytes()
    require(len(raw)<=limits.manifest and hashlib.sha256(raw).hexdigest()==manifest_sha,'staged manifest changed')
    value=unique_json(raw)
    require(set(value)=={'schema','context','files'} and value['schema']=='coverage-producer-bundle-v1','bad staged schema')
    validate_context(value['context']);require(value['context']==context,'staged context changed')
    require(isinstance(value['files'],list) and 0<len(value['files'])<limits.members,'staged file count')
    expected={'bundle.json'};canonical=set();folded=set();files={};total=len(raw)
    for record in value['files']:
        require(set(record)=={'canonical','archive_path','sha256','size','mode'},'bad staged record')
        logical=str(canonical_path(record['canonical']));relative=record['archive_path']
        require(logical not in canonical and logical.casefold() not in folded
                and re.fullmatch(r'payload/[0-9]{8}',relative) and relative not in expected,'staged aliases')
        require(type(record['size']) is int and 0<=record['size']<=limits.file
                and record['mode'] in ('100644','100755'),'staged size/mode differs')
        physical=safe_components(root/relative)
        require(physical.is_file() and physical.stat().st_size==record['size']
                and sha256(physical)==record['sha256']
                and ('100755' if physical.stat().st_mode&0o100 else '100644')==record['mode'],'staged file changed')
        total+=record['size'];require(total<=limits.expanded,'staged size limit')
        canonical.add(logical);folded.add(logical.casefold());expected.add(relative)
        files[logical]={'physical':str(physical),'sha256':record['sha256'],'mode':record['mode'],'size':record['size']}
    observed=set()
    for path in root.rglob('*'):
        safe_components(path)
        relative=str(path.relative_to(root))
        if path.is_dir():require(relative=='payload','extra staged directory')
        else:require(path.is_file(),'special staged file');observed.add(relative)
    require(observed==expected,'extra/missing staged file')
    require(any(record['sha256']==context['source_snapshot_sha256'] for record in files.values()),'staged source pin absent')
    return {'schema':'coverage-restored-bundle-v1','context':dict(context),'archive_sha256':archive_sha,
            'manifest_sha256':manifest_sha,'files':files,'formal_admission':False}
