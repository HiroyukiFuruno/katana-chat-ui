"""Static filesystem/stream call inventory; never executes the inspected source."""
import argparse
import ast
import inspect
import json
from pathlib import Path, PurePath
import shutil
import sys

# PurePath操作を除いたPathの公開callableを採る。samefile等を手書きsubsetへ落とさない。
PATH_IO = frozenset(name for name in dir(Path) if not name.startswith("_")
                    and callable(getattr(Path, name)) and not hasattr(PurePath, name))
SHUTIL_PURE = frozenset(("get_archive_formats", "get_unpack_formats", "register_archive_format",
    "unregister_archive_format", "register_unpack_format", "unregister_unpack_format", "ignore_patterns"))
SHUTIL_IO = frozenset(name for name, value in vars(shutil).items()
                      if not name.startswith("_") and inspect.isfunction(value) and name not in SHUTIL_PURE)
OS_IO = frozenset(("open", "fdopen", "read", "write", "stat", "lstat", "fstat", "scandir", "listdir",
    "access", "chmod", "fchmod", "chown", "utime", "rename", "replace", "remove", "unlink", "mkdir",
    "makedirs", "rmdir", "removedirs", "link", "symlink", "readlink", "walk", "fwalk", "sendfile",
    "copy_file_range", "truncate", "ftruncate", "fsync", "getcwd"))
OS_PATH_IO = frozenset(("exists", "lexists", "isfile", "isdir", "islink", "ismount", "samefile",
    "getsize", "getmtime", "getatime", "getctime", "realpath"))
STREAM_IO = frozenset(("read", "read1", "readall", "readinto", "readinto1", "readline", "readlines",
    "write", "writelines", "seek", "tell", "truncate", "flush", "close", "fileno", "isatty"))


def source_files(root):
    root = Path(root)
    for path in sorted((root / "scripts/coverage").rglob("*.py")):
        if path.name.startswith(("test_", "unit_")):
            continue
        if path.is_symlink() or any(parent.is_symlink() for parent in path.parents):
            raise ValueError("symlink in audit source")
        if path.is_file():
            yield path


def imported_names(tree):
    result = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                result[alias.asname or alias.name.split(".")[0]] = alias.name if alias.asname else alias.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                result[alias.asname or alias.name] = node.module + "." + alias.name
    return result


def qualified(node, imports):
    if isinstance(node, ast.Name):
        return imports.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        prefix = qualified(node.value, imports)
        return prefix + "." + node.attr if prefix else None
    return None


def category(call, imports):
    if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, (ast.Dict, ast.List, ast.Set, ast.Tuple, ast.Constant)):
        return None
    target = qualified(call.func, imports)
    if target in {"open", "builtins.open", "io.open"}:
        return "file open"
    if target and target.startswith("shutil.") and target.split(".")[-1] in SHUTIL_IO:
        return "shutil filesystem"
    if target and target.startswith("os.path.") and target.split(".")[-1] in OS_PATH_IO:
        return "os.path metadata"
    if target and target.startswith("os.") and target.count(".") == 1 and target.split(".")[-1] in OS_IO:
        return "os filesystem"
    if isinstance(call.func, ast.Attribute) and call.func.attr in PATH_IO:
        return "Path filesystem/context"
    if isinstance(call.func, ast.Attribute) and call.func.attr in STREAM_IO:
        return "data stream"
    return None


def responsibility(name, call):
    if name.endswith(('common_chain.py','measure_mac.py','source_guard.py')):
        return 'trusted Git T bootstrap and actual physical Git source S; owned fresh measurement/receipt outputs only; canonical artifact records remain explicit'
    if name.endswith(('chain_native.py','chain_artifacts.py','chain_aggregate.py','chain_package.py')):
        return 'primary pinned data-only archive/flat staging through ancestor-pinned capabilities; explicit canonical prefix records separated from actual Git S and code T; source source paths verified not overwritten'
    if name.endswith(('common_engine.py','chain_consume.py','cohort_origin.py','tool_authority.py','chain_context.py','measurement_v2.py')):
        return 'canonical SHA-linked data read through explicit io; actual Git S, Git workflow T, own-job installed LLVM, primary event and output controls are separate physical authorities'
    if name.endswith(('native/window_lifecycle.py','native/clipboard_contract.py')):
        return 'container private DISPLAY-only public X11 WM protocol and owned paint receipts; physical helper bytes from readonly T; no shared desktop'
    if name.endswith(('native_image.py','native/focus_stage.py')):
        return 'host physical owned CI image/snapshot/seal creation; immutable canonical records and container paths are separate identities'
    if '/native/focus/' in name:
        return 'container physical private Xvfb/DBus/IBus, exact instrumented binary and fresh raw; source/seals are readonly verified inputs'
    if name.endswith(('native_contract.py','native_roles.py')):
        return 'canonical SHA-linked native source/Cargo/profile records via explicit io; container paths are semantic identities'

    if name.endswith('mac_measurement.py'):
        return 'all SHA-linked canonical measurement inputs through explicit io; physical returned Paths are read only; local validator creates owned physical capture receipts'
    if name.endswith('capture_driver.py'):
        return 'owned physical Mac capture output via ancestor-pinned dirfd; original child exit is retained; no canonical relocation during producer creation'
    if name.endswith("execution_authority.py"):
        return "trusted physical executing modules/System Git/.git authority only; canonical pinned source identities compared separately; fixed read-only Git subprocess boundary"
    if name.endswith("native_bootstrap.py"):
        return "pinned physical Mac ZIP/blob staging and dirfd-exclusive ignored/external evidence install; candidate source is checked not overwritten; original records stay canonical"
    if name.endswith("native_job.py"):
        return "physical exact CI checkout/private temp and owned native outputs; canonical records use explicit io; real build/probe subprocess is mocked only in UNIT"
    if name.endswith(("semantic_ready.py","v7_binding.py","v8_binding.py")):
        return "canonical SHA-linked records through explicit io; trusted executing-code and real candidate Git authority are separate physical capabilities"
    if name.endswith(("transport_v7.py","transport_v8.py","admission_execution.py")):
        return "physical transport controls/authority locators versus explicit canonical records/output; same official JSON metrics; no admission fallback"
    if name.endswith("publish_native_bootstrap.py"):
        return "Root local physical reviewed documents and fixed-repository Git blob/comment transport; no producer approval or code loading from restored data"
    if name.endswith("prefix_materialize.py"):
        return "pinned physical flat inputs and dirfd-exclusive explicit prefix output; original canonical JSON bytes never rewritten"
    if name.endswith(("root_documents.py","publish_root_documents.py")):
        return "existing Root document physical bytes / fixed-repository Git blob transport, external SHA256 and OID checked; no approval"
    if name.endswith("transport_v6.py"):
        return "primary metadata and pinned staging/prefix controls through shared directory capability; no collector or formal admission"
    if name.endswith("directory_io.py"):
        return "all-ancestor POSIX directory capability; relative nofollow mkdir/open and current-path inode verification"
    if name.endswith("attempt_binding.py") and ast.unparse(call).startswith("value.replace("):
        return "pure UTC timestamp normalization; no filesystem access"
    if name.endswith("safe_bundle.py") and isinstance(call.func,ast.Attribute) and call.func.attr=="is_dir":
        return "in-memory ZipInfo directory metadata over a pinned archive; no checkout access"
    if name.endswith("safe_bundle.py"):
        return "pinned physical ZIP stream or dirfd-exclusive fresh staging path; no archive path extraction into checkout"
    if name.endswith("package_bundle.py"):
        return "validated physical input and fresh producer staging bytes; no source JSON rewrite"
    if name.endswith(("restore_review.py","transport_restore.py")):
        return "physical restored byte verification under explicit staging root; no formal admission"
    if name.endswith("matrix/collector.py") and ast.unparse(call).startswith("producer_id.replace("):
        return "pure string producer-ID sanitation; conservative Path.replace name match, no filesystem access"
    if name.endswith("io_audit.py"):
        return "physical source AST inventory only; inspected source is not executed"
    if name.endswith("matrix/io_paths.py"):
        return "explicit physical root/component/inode guard; canonical values remain identities"
    if name.endswith(("capture.py", "capture_bundle.py")):
        return "initial Mac physical identity capture and byte-preserving bundle copy; not relocated execution"
    if name.endswith(("native/build.py", "native/probe.py", "native/presentation.py")):
        return "container physical paths /workspace,/artifacts,/cov-target; host transfer checked separately"
    if name.endswith("native/run.py"):
        return "host physical paths resolved explicitly by io; fresh output copies preserve original input bytes"
    if name.endswith(("transport_fetch.py", "verify_transport.py")):
        return "physical archive/API diagnostic stage; canonical restore/live admission remains incomplete"
    if name.endswith("safe_output.py"):
        return "physical output containment and symlink/overlap metadata guard"
    return "validated physical Path/stream or trusted code bootstrap; immutable record identity remains canonical"


def scan(root):
    root = Path(root)
    records = []
    for path in source_files(root):
        source = path.read_text()
        tree = ast.parse(source, filename=str(path))
        imports = imported_names(tree)
        parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            kind = category(node, imports)
            if kind is None:
                continue
            current, function = node, "<module>"
            while current in parents:
                current = parents[current]
                if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    function = current.name
                    break
            name = str(path.relative_to(root))
            records.append({"file": name, "function": function, "line": node.lineno,
                "column": node.col_offset, "end_line": node.end_lineno, "end_column": node.end_col_offset,
                "expression": ast.get_source_segment(source, node), "ast": ast.dump(node, include_attributes=False),
                "category": kind, "responsibility": responsibility(name, node)})
    return sorted(records, key=lambda record: (record["file"], record["line"], record["column"]))


def policy():
    return {"schema": "coverage-filesystem-audit-v4", "source_glob": "scripts/coverage/**/*.py",
        "excluded_name_prefixes": ["test_", "unit_"], "python": sys.version,
        "path_methods_from_stdlib_minus_purepath": sorted(PATH_IO), "shutil_functions": sorted(SHUTIL_IO),
        "shutil_pure_exceptions": sorted(SHUTIL_PURE), "os_functions": sorted(OS_IO),
        "os_path_functions": sorted(OS_PATH_IO), "stream_methods": sorted(STREAM_IO),
        "scope": "conservative direct Python filesystem/context/stream API-family call inventory; known pure-string matches are labeled; subprocess internals and implicit context exits are separate boundaries"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps({"policy": policy(), "calls": scan(args.root)}, indent=2))
