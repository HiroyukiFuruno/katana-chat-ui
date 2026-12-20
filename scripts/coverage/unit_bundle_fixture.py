"""UNIT ZIP bytes only, never actual objects/profiles/LLVM or approval evidence."""
import hashlib
import io
import json
import stat
import zipfile
import warnings
from github_binding import REPOSITORY

CONTEXT={'producer':'mac-workspace-all-features','repository':REPOSITORY,'candidate_head':'a'*40,
         'run_id':40,'run_attempt':1,'job_key':'mac-workspace-all-features','source_snapshot_sha256':hashlib.sha256(b'{"UNIT": true}\n').hexdigest()}


def make_bundle(context=None, payloads=None, mutate=None, extras=(), compression=zipfile.ZIP_STORED):
    context=dict(CONTEXT if context is None else context)
    payloads=[('/canonical/workspace/source.json',b'{"UNIT": true}\n','100644'),
              ('/canonical/toolchain/tool',b'UNIT not executable code\x00','100755')] if payloads is None else payloads
    files=[{'canonical':name,'archive_path':'payload/'+format(i,'08d'),'sha256':hashlib.sha256(data).hexdigest(),
            'size':len(data),'mode':mode} for i,(name,data,mode) in enumerate(payloads)]
    manifest={'schema':'coverage-producer-bundle-v1','context':context,'files':files}
    if mutate:mutate(manifest)
    raw=json.dumps(manifest,sort_keys=True).encode()
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w') as archive:
        info=zipfile.ZipInfo('bundle.json');info.create_system=3;info.external_attr=(stat.S_IFREG|0o644)<<16
        archive.writestr(info,raw)
        for i,(_,data,_) in enumerate(payloads):
            info=zipfile.ZipInfo('payload/'+format(i,'08d'));info.create_system=3
            info.external_attr=(stat.S_IFREG|0o644)<<16;info.compress_type=compression
            archive.writestr(info,data)
        for info,data in extras:
            with warnings.catch_warnings(record=True) as observed:
                warnings.simplefilter('always',UserWarning)
                archive.writestr(info,data)
            assert all(item.category is UserWarning and str(item.message).startswith('Duplicate name:') for item in observed)
    return stream.getvalue(),hashlib.sha256(raw).hexdigest(),manifest
