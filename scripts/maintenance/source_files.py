"""Git管理対象の実装ファイルを言語と配置の両方から列挙する。"""

from pathlib import Path
import json
import os
import subprocess


CODE_SUFFIXES = frozenset(
    ".rs .py .pyi .sh .bash .zsh .fish .nu .ps1 .psm1 .bat .cmd .js .mjs .cjs "
    ".jsx .ts .tsx .mts .cts .vue .svelte .html .css .scss .sass .less .svg "
    ".c .h .cc .hh .cpp .hpp .cxx .m .mm .go .java .kt .kts .scala .swift "
    ".cs .fs .fsx .vb .rb .rake .php .pl .pm .lua .r .jl .ex .exs .erl .hrl "
    ".hs .lhs .ml .mli .clj .cljs .cljc .edn .dart .zig .nim .sql .graphql "
    ".gql .proto .tf .hcl .yaml .yml .toml .just .cmake .gradle .groovy"
    .split()
)
DATA_SUFFIXES = frozenset(
    ".md .rst .txt .json .jsonl .csv .tsv .lock .png .jpg .jpeg .gif .webp "
    ".ico .icns .ttf .otf .woff .woff2 .pdf .zip .gz .xz .bz2 .zst .tar "
    ".snap .stderr .stdout .log .profraw .profdata .sha256 .patch .diff .ico"
    .split()
)
CODE_NAMES = frozenset(
    {"Justfile", "justfile", ".justfile", "Makefile", "GNUmakefile", "Dockerfile",
     "Containerfile", "Rakefile", "Gemfile", "Vagrantfile", "Jenkinsfile"}
)


def git(root: Path, *arguments: str) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(root), *arguments], capture_output=True, check=False,
        env={name: value for name, value in os.environ.items() if not name.startswith("GIT_")},
    )
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", errors="replace").strip())
    return result.stdout


def names(output: bytes) -> set[str]:
    return {name.decode("utf-8") for name in output.split(b"\0") if name}


def candidates(root: Path, *, changed: bool, base: str) -> list[Path]:
    selected = names(git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"))
    if changed:
        baseline = git(root, "merge-base", base, "HEAD").decode().strip()
        differences = names(git(root, "diff", "--name-only", "-z", baseline))
        untracked = names(git(root, "ls-files", "-z", "--others", "--exclude-standard"))
        selected &= differences | untracked
    return [root / name for name in sorted(selected)
            if (root / name).exists() or (root / name).is_symlink()]


def implementation(path: Path) -> bool:
    suffix = path.suffix.lower()
    if path.name in CODE_NAMES or suffix in CODE_SUFFIXES or path.name.startswith("Dockerfile."):
        return True
    if path.name.endswith((".schema.json", "-schema.json")) or path.name in {"schema.json", "package.json"}:
        return True
    if path.is_symlink():
        return suffix == ".json" or suffix not in DATA_SUFFIXES
    with path.open("rb") as source:
        first = source.readline(4096)
    if first.startswith(b"#!"):
        return True
    if suffix == ".json":
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, UnicodeError):
            return False
        marker = value.get("$schema") if isinstance(value, dict) else None
        return isinstance(marker, str) and marker.startswith(
            ("https://json-schema.org/", "http://json-schema.org/")
        )
    if suffix in DATA_SUFFIXES or path.name.startswith(("LICENSE", "NOTICE", "COPYING")):
        return False
    # 未知の言語も既知のデータ形式以外は検査し、配置による対象漏れを防ぐ。
    return True
