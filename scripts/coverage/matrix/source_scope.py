"""Derive the entire requested workspace source scope from pinned Cargo metadata."""
from io_paths import io_operation
from pathlib import Path
import os
import re
import tomllib
from artifacts import checked_json, require
from coverage_data import document, preserve_functions, without_percent

@io_operation
def workspace_sources(plan, snapshot, member_manifests=None, *, io=None):
    root = Path(plan['workspace'])
    metadata = checked_json(plan['workspace_metadata'], io=io)
    require(metadata['version'] == 1 and metadata['workspace_root'] == str(root), 'Cargo metadata workspace differs')
    members = metadata['workspace_members']
    packages = {package['id']: package for package in metadata['packages']}
    require(members and len(members) == len(set(members)) and (set(members) == set(packages)), 'incomplete no-deps workspace metadata')
    root_manifest = tomllib.loads(io.physical(root / 'Cargo.toml').read_text())
    declared = root_manifest['workspace']['members']
    require((member_manifests is not None or len(declared) == 7) and all((not any((c in member for c in '*?[')) for member in declared)), 'unsupported changed workspace declaration')
    roots = []
    for member in members:
        package = packages[member]
        manifest = Path(package['manifest_path'])
        require(manifest.is_relative_to(root) and str(manifest.relative_to(root)) in snapshot, 'workspace manifest is outside original source identity')
        actual = tomllib.loads(io.physical(manifest).read_text())['package']
        version = actual['version']
        if version == {'workspace': True}:
            version = root_manifest['workspace']['package']['version']
        require(actual['name'] == package['name'] and version == package['version'], 'Cargo metadata package identity differs')
        roots.append(str(manifest.parent))
    require(set(roots) == {str(root / path) for path in declared}, 'workspace member omitted/added')
    if member_manifests is not None:
        require({str(Path(item['path']).parent) for item in member_manifests} == set(roots), 'reviewed workspace member omitted/added')
    candidates = {str(root / name) for name in snapshot if name.endswith('.rs') and any(((root / name).is_relative_to(member) for member in roots))}
    observed = {str(path) for member in roots for path in io.files(member, '*.rs')}
    require(candidates and observed == candidates, 'workspace Rust source omitted/added')
    return {'metadata': plan['workspace_metadata'], 'members': sorted(roots), 'sources': sorted(candidates)}

def validate_scoped(audit, scoped, scope, ignore):
    full, final = document(audit), document(scoped)
    preserve_functions(audit, scoped)
    preserve_functions(scoped, audit)
    sources = set(scope["sources"])
    regex = re.compile(ignore)
    def canonical(filename):
        return os.path.normpath(filename)

    expected = {}
    for file in full["files"]:
        filename = canonical(file["filename"])
        if filename in sources and not regex.search(file["filename"]):
            require(filename not in expected, "ambiguous workspace source aliases")
            expected[filename] = file
    observed = {canonical(file["filename"]): file for file in final["files"]}
    require(len(observed) == len(final["files"]), "duplicate scoped source aliases")
    require(expected.keys() == observed.keys(),
            f"workspace cfg/source mapping missing/extra: "
            f"missing={sorted(expected.keys() - observed.keys())[:3]}, "
            f"extra={sorted(observed.keys() - expected.keys())[:3]}")
    for filename, original in expected.items():
        left, right = without_percent(original), without_percent(observed[filename])
        left["filename"] = canonical(left["filename"])
        right["filename"] = canonical(right["filename"])
        require(left == right, f"scoped official file counters/mapping changed: {filename}")
    return {"scope_files": len(observed), "unfiltered_files": len(full["files"]),
            "outside_metric_files": sorted(full_file["filename"] for full_file in full["files"]
                                           if canonical(full_file["filename"]) not in expected)}
