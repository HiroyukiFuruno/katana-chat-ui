"""Validate official LLVM JSON without synthesizing coverage counts."""
from io_paths import io_operation
from collections import Counter, defaultdict
import math
import os
from pathlib import Path
from artifacts import require, sha256
SUMMARY_KINDS = {'branches', 'functions', 'instantiations', 'lines', 'mcdc', 'regions'}

def integer(value):
    require(type(value) is int and value >= 0, "invalid coverage integer")
    return value

def summary(value):
    require(set(value) == SUMMARY_KINDS, "missing/unknown summary kind")
    for item in value.values():
        require(set(item) in ({"count", "covered", "percent"},
                             {"count", "covered", "notcovered", "percent"}),
                "invalid summary fields")
        count, covered = integer(item["count"]), integer(item["covered"])
        require(covered <= count, "covered exceeds count")
        if "notcovered" in item:
            require(integer(item["notcovered"]) == count - covered,
                    "inconsistent notcovered")
        percent = item["percent"]
        require(type(percent) in (int, float) and math.isfinite(percent)
                and 0 <= percent <= 100, "invalid percent")

def region_shape(region, files):
    require(isinstance(region, list) and len(region) == 8, "invalid region")
    for value in region:
        integer(value)
    require(region[5] < len(files) and region[6] < len(files), "invalid region file id")
    return tuple(region[:4]) + (files[region[5]], files[region[6]], region[7])

def branch_shape(branch, files):
    require(isinstance(branch, list) and len(branch) == 9, "invalid branch")
    for value in branch:
        integer(value)
    require(branch[6] < len(files) and branch[7] < len(files), "invalid branch file id")
    return tuple(branch[:4]) + (files[branch[6]], files[branch[7]], branch[8])

def function_shape(function):
    require(set(function) == {"branches", "mcdc_records", "count", "filenames",
                              "name", "regions"}, "invalid function fields")
    require(isinstance(function["name"], str) and function["name"], "missing function name")
    files = function["filenames"]
    require(isinstance(files, list) and files and all(isinstance(f, str) for f in files),
            "invalid function filenames")
    integer(function["count"])
    require(function["mcdc_records"] == [], "unsupported nonempty mcdc mapping")
    regions = tuple(region_shape(r, files) for r in function["regions"])
    branches = tuple(branch_shape(b, files) for b in function["branches"])
    return function["name"], tuple(files), regions, branches

def segment_shape(segment):
    require(isinstance(segment, list) and len(segment) == 6, "invalid segment")
    for value in segment[:3]:
        integer(value)
    require(all(type(value) is bool for value in segment[3:]), "invalid segment flags")
    return tuple(segment[:2] + segment[3:])

def document(value):
    require(set(value) in ({"data", "type", "version"},
                           {"data", "type", "version", "cargo_llvm_cov"}), "invalid export fields")
    if "cargo_llvm_cov" in value:
        metadata = value["cargo_llvm_cov"]
        require(set(metadata) == {"version", "manifest_path"} and metadata["version"] == "0.9.1",
                "unknown cargo baseline metadata")
    require(value["type"] == "llvm.coverage.json.export" and value["version"] == "3.1.0",
            "unsupported official export schema")
    require(isinstance(value["data"], list) and len(value["data"]) == 1,
            "expected exactly one full official export")
    data = value["data"][0]
    require(set(data) == {"files", "functions", "totals"}, "incomplete export")
    require(isinstance(data["files"], list) and data["files"], "missing files")
    require(isinstance(data["functions"], list) and data["functions"], "missing functions")
    summary(data["totals"])
    filenames = []
    for file in data["files"]:
        require(set(file) == {"branches", "mcdc_records", "expansions", "filename",
                              "segments", "summary"}, "incomplete file mapping")
        require(isinstance(file["filename"], str), "invalid filename")
        filenames.append(file["filename"])
        require(file["mcdc_records"] == [] and file["expansions"] == [],
                "unsupported nonempty mcdc/expansion mapping; do not omit it")
        for segment in file["segments"]:
            segment_shape(segment)
        for branch in file["branches"]:
            branch_shape(branch, [file["filename"]])
        summary(file["summary"])
    require(len(filenames) == len(set(filenames)), "duplicate file mapping")
    for function in data["functions"]:
        function_shape(function)
    for kind in SUMMARY_KINDS:
        for field in ("count", "covered"):
            require(sum(f["summary"][kind][field] for f in data["files"])
                    == data["totals"][kind][field], f"file total mismatch: {kind}/{field}")
    return data

def without_percent(value):
    if isinstance(value, dict):
        return {key: without_percent(item) for key, item in value.items() if key not in {"percent", "cargo_llvm_cov"}}
    if isinstance(value, list):
        return [without_percent(item) for item in value]
    return value

def same_measurement(original, reproduced):
    document(original)
    document(reproduced)
    require(without_percent(original) == without_percent(reproduced),
            "original counts/functions/regions/segments differ")

def _counter_subset(original, current, message):
    require(not (Counter(original) - Counter(current)), message)

def _function_counts(function):
    values = [function["count"]] + [r[4] for r in function["regions"]]
    for branch in function["branches"]:
        values.extend(branch[4:6])
    return values

def preserve_functions(original, current, counters=True):
    before, after = document(original), document(current)
    before_shapes = [function_shape(f) for f in before["functions"]]
    after_shapes = [function_shape(f) for f in after["functions"]]
    require(len(set(before_shapes)) == len(before_shapes)
            and len(set(after_shapes)) == len(after_shapes),
            "ambiguous duplicate function shape")
    mapped = dict(zip(after_shapes, after["functions"]))
    require(set(before_shapes) <= mapped.keys(), "function/region/branch mapping missing")
    for shape, function in zip(before_shapes, before["functions"]):
        if counters:
            candidate = mapped[shape]
            require(all(a >= b for a, b in zip(_function_counts(candidate),
                                              _function_counts(function))),
                    "function counter decreased")
    return before, after

def preserve_mapping(original, current, counters=True):
    before, after = preserve_functions(original, current, counters)
    after_files = {file["filename"]: file for file in after["files"]}
    for file in before["files"]:
        require(file["filename"] in after_files, "source file mapping missing")
        target = after_files[file["filename"]]
        segments = defaultdict(list)
        for item in target["segments"]:
            segments[segment_shape(item)].append(item[2])
        _counter_subset((segment_shape(s) for s in file["segments"]),
                        (segment_shape(s) for s in target["segments"]),
                        "source segment mapping missing")
        for item in file["segments"]:
            if counters:
                require(any(value >= item[2] for value in segments[segment_shape(item)]),
                        "source segment counter decreased")
        require(file["branches"] == target["branches"] or not counters,
                "changed file branch mapping requires supported counter comparison")
        for kind in SUMMARY_KINDS:
            require(target["summary"][kind]["count"] >= file["summary"][kind]["count"],
                    "source summary denominator decreased")

@io_operation
def source_identity(value, workspace, snapshot, *, io=None):
    data = document(value)
    root = Path(workspace)
    paths = {f['filename'] for f in data['files']}
    paths.update((p for f in data['functions'] for p in f['filenames']))
    for filename in paths:
        path = Path(os.path.normpath(filename))
        if path.is_relative_to(root):
            relative = str(path.relative_to(root))
            require(relative in snapshot, f'untracked source mapping: {relative}')
            actual = io.source_alias(filename, path)
            require(actual.is_file() and sha256(actual) == snapshot[relative], f'mapped source SHA differs: {relative}')

def strict_gate(value, threshold=100, max_uncovered=0):
    require(type(threshold) is int and type(max_uncovered) is int
            and threshold == 100 and max_uncovered == 0, "coverage threshold weakening")
    lines = document(value)["totals"]["lines"]
    require(lines["count"] > 0, "empty measured denominator")
    uncovered = lines["count"] - lines["covered"]
    return {"count": lines["count"], "covered": lines["covered"],
            "uncovered": uncovered, "admission": uncovered == 0}
