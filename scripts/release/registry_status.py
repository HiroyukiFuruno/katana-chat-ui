"""KCU の既存 crate について公式 sparse index で公開状態を判定する。"""
import json
import re
import subprocess
import sys


def classify(package, version, data):
    versions = {}
    for line in data.splitlines():
        row = json.loads(line)
        if not isinstance(row, dict) or row.get("name") != package:
            raise ValueError("unexpected index entry")
        key = row.get("vers")
        if not isinstance(key, str) or not key or key in versions:
            raise ValueError("missing or duplicate version")
        if type(row.get("yanked")) is not bool or not re.fullmatch(
            "[a-f0-9]{64}", str(row.get("cksum", ""))
        ):
            raise ValueError("invalid index metadata")
        versions[key] = row["yanked"]
    if not versions:
        raise ValueError("empty registry response")
    if versions.get(version):
        raise ValueError("target version was yanked")
    return "published" if version in versions else "absent"


def lookup(package, version):
    if not re.fullmatch(r"katana-[a-z-]+", package):
        raise ValueError("unexpected package name")
    url = f"https://index.crates.io/{package[:2]}/{package[2:4]}/{package}"
    data = subprocess.check_output([
        "curl", "--fail", "--silent", "--show-error", "--max-time", "20",
        "--header", "Cache-Control: no-cache", url,
    ])
    return classify(package, version, data)


if __name__ == "__main__":
    try:
        print(lookup(*sys.argv[1:]))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"crates.io lookup failed for {sys.argv[1]}: {error}")
