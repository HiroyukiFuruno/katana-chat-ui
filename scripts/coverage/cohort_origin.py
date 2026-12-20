"""Separate executing Git code T from measured source S; artifacts never select code."""
import os
from pathlib import Path
from common import require,checked_json,source_modes,snapshot,head
from execution_authority import CodeAuthority,GitAuthority,file_identity
from io_paths import canonical_path,safe_components,IdentityIO

EXTRA_CODE={'scripts/maintenance/cargo-guard','scripts/maintenance/cargo-guard.py','scripts/maintenance/init-cargo-target.py',
    'scripts/screenshot/linux/run-xvfb.sh','scripts/screenshot/linux/run-window-manager.sh','scripts/hooks/dispatch.py'}
ENTRYPOINTS={'Justfile','.github/workflows/ci.yml','.github/workflows/release.yml','.github/workflows/release-preflight.yml'}


def code_names(hashes):
    result={name for name in hashes if name.startswith('scripts/coverage/')}|EXTRA_CODE
    require(result<=set(hashes),'executing code closure missing from measured source')
    return result


def create_origin(code_root,source_root,source_record,context=None,*,io):
    code_root=safe_components(canonical_path(code_root));source_root=canonical_path(source_root)
    safe_components(io.physical(source_root))
    hashes=checked_json(source_record,io=io);modes=source_modes(source_root,hashes,io=io)
    require(snapshot(source_root,io=io)==hashes,'subject S changed before code-origin binding')
    require(ENTRYPOINTS<=set(hashes),'workflow/normal/release entrypoint closure missing')
    scripts={name:file_identity(code_root/name) for name in sorted(code_names(hashes))}
    entrypoints={name:file_identity(code_root/name) for name in sorted(ENTRYPOINTS)}
    require(all(row=={'sha256':hashes[name],'mode':modes[name]} for name,row in {**scripts,**entrypoints}.items()),'executing T code/workflow differs from source S reviewed closure')
    if os.environ.get('GITHUB_ACTIONS')=='true':
        require(context is not None and context['workflow_sha']==head(code_root,io=IdentityIO()),'workflow Git code T differs')
        authority=GitAuthority(code_root,context['workflow_sha']);tree_id,tree=authority.tree(context['workflow_sha'])
        for name,row in {**scripts,**entrypoints}.items():
            require(name in tree and tree[name]['mode']==row['mode'],'workflow code tree/mode differs')
        blobs=authority.objects(list(dict.fromkeys(tree[name]['oid'] for name in {**scripts,**entrypoints})),'blob')
        for name,row in {**scripts,**entrypoints}.items():
            body=blobs[tree[name]['oid']]
            import hashlib
            require(hashlib.sha256(body).hexdigest()==row['sha256'],'workflow Git code bytes differ')
        authority.verify();kind='workflow-git';commit=context['workflow_sha']
    else:
        require(context is None,'local cannot claim a workflow code origin');kind='local-worktree';commit=head(code_root,io=IdentityIO())
    return {'schema':'coverage-executing-code-v1','kind':kind,'code_root':str(code_root),'code_commit':commit,
        'source_snapshot':dict(source_record),'scripts':scripts,'entrypoints':entrypoints}


def origin_shape(record,hashes,modes,source_record):
    require(set(record)=={'schema','kind','code_root','code_commit','source_snapshot','scripts','entrypoints'}
        and record['schema']=='coverage-executing-code-v1' and record['source_snapshot']==source_record,'code origin/source schema differs')
    canonical_path(record['code_root'])
    require(ENTRYPOINTS<=set(hashes) and set(record['entrypoints'])==ENTRYPOINTS
        and set(record['scripts'])==code_names(hashes),'code T/workflow closure missing/extra paths')
    require(all(row=={'sha256':hashes[name],'mode':modes[name]} for name,row in {**record['scripts'],**record['entrypoints']}.items()),'code T bytes/modes differ from source S closure')
    require(record['kind'] in {'workflow-git','local-worktree'},'unknown executing-code context')
    return record


def verify_origin(record,hashes,modes,source_record,context=None):
    origin_shape(record,hashes,modes,source_record)
    if context is not None:require(record['kind']=='workflow-git' and record['code_commit']==context['workflow_sha'],'producer workflow code T differs')
    else:require(record['kind']=='local-worktree','local code context differs')
    return record
