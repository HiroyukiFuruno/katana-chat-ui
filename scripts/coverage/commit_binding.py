"""Prove a reviewed worktree snapshot is exactly the committed candidate tree."""
import hashlib
import re
import os
from pathlib import Path
import subprocess
from common import require, head, snapshot as current_snapshot, source_modes
from io_paths import io_operation

def parse_tree(raw):
    result = {}
    for record in raw.split(b"\0"):
        if not record:
            continue
        description, name = record.split(b"\t", 1)
        mode, kind, oid = description.decode().split()
        name = name.decode()
        require(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", oid), "invalid Git blob object ID")
        require(kind == "blob" and mode in {"100644", "100755"}, "unsupported candidate tree entry")
        require(name not in result and not Path(name).is_absolute() and ".." not in Path(name).parts,
                "ambiguous/escaping candidate tree path")
        if name.startswith(("tmp/", ".codex-attachments/")):
            continue
        result[name] = {"mode": mode, "oid": oid}
    return result

def verify_blob_stream(payload, requested, snapshot):
    offset = 0
    for name, oid in requested:
        end = payload.find(b"\n", offset)
        require(end >= offset, "truncated Git blob header")
        header = payload[offset:end].decode().split()
        require(len(header) == 3 and header[:2] == [oid, "blob"], "Git returned a different object")
        size = int(header[2])
        require(size >= 0, "invalid Git blob size")
        start, finish = end + 1, end + 1 + size
        require(finish < len(payload) and payload[finish:finish + 1] == b"\n", "truncated Git blob")
        require(hashlib.sha256(payload[start:finish]).hexdigest() == snapshot[name],
                "committed blob differs from measured snapshot: " + name)
        offset = finish + 1
    require(offset == len(payload), "unexpected Git blob output")

@io_operation
def bind_committed_snapshot(root, candidate_head, snapshot, modes, *, io=None):
    raw = subprocess.check_output(['git', 'ls-tree', '-rz', '--full-tree', candidate_head], cwd=io.physical(root))
    tree = parse_tree(raw)
    verify_tree_snapshot(tree, snapshot, modes)
    requested = [(name, tree[name]['oid']) for name in sorted(snapshot)]
    batch = ''.join((oid + '\n' for _, oid in requested)).encode()
    result = subprocess.run(['git', 'cat-file', '--batch'], input=batch, cwd=io.physical(root), stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    require(result.returncode == 0 and (not result.stderr), 'cannot read committed candidate blobs')
    verify_blob_stream(result.stdout, requested, snapshot)
    tree_id = subprocess.check_output(['git', 'rev-parse', candidate_head + '^{tree}'], cwd=io.physical(root), text=True).strip()
    return {'candidate_head': candidate_head, 'tree': tree_id, 'paths': len(snapshot), 'all_candidate_blobs_sha256_match': True, 'all_modes_match': True}

def verify_tree_snapshot(tree, snapshot, modes):
    require(set(modes) == set(snapshot), "measured modes/source paths differ")
    require(set(tree) == set(snapshot), "committed candidate path set differs from measured source")
    require(all(modes[name] in {"100644", "100755"} and tree[name]["mode"] == modes[name]
                for name in snapshot), "committed file mode differs")

@io_operation
def bind_reviewed_candidate(root, review, snapshot, modes, *, io=None, git_authority=None):
    require(set(modes) == set(snapshot) and all((v in {'100644', '100755'} for v in modes.values())), 'invalid measured source modes')
    if git_authority is not None:
        require(review['candidate_head'] is not None and git_authority.candidate_head==review['candidate_head'],'explicit Git authority candidate differs')
        for name,digest in snapshot.items():
            require(not Path(name).is_absolute() and '..' not in Path(name).parts,'restored source path escape')
            from execution_authority import file_identity
            require(file_identity(io.physical(root/name))=={'sha256':digest,'mode':modes[name]},'restored candidate bytes/mode differ')
        return {'context':'committed-candidate',**git_authority.bind(snapshot,modes)}
    require(current_snapshot(root, io=io) == snapshot and source_modes(root, snapshot, io=io) == modes, 'reviewed candidate worktree bytes/modes differ')
    actual_head = head(root, io=io)
    status = subprocess.check_output(['git', 'status', '--porcelain', '--untracked-files=all'], cwd=io.physical(root), text=True)
    if status:
        require(os.environ.get('GITHUB_ACTIONS') != 'true' and review['candidate_head'] is None, 'dirty source is local quality only, never a committed candidate')
        require(actual_head == review['base_head'], 'dirty candidate base HEAD differs')
        return {'context': 'worktree-quality', 'base_head': actual_head, 'candidate_head': None, 'paths': len(snapshot), 'all_worktree_sha256_match': True, 'all_modes_match': True}
    require(review['candidate_head'] is not None and actual_head == review['candidate_head'], 'committed candidate HEAD differs or has not been bound by independent review')
    return {'context': 'committed-candidate', **bind_committed_snapshot(root, actual_head, snapshot, modes, io=io)}
