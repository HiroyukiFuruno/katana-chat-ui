"""Shared UNIT fixtures for the coverage matrix test modules."""

from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from artifacts import artifact

FIXTURES = Path(__file__).resolve().parents[3] / "tmp/verification/release-resume-20261119/coverage-matrix/unit-fixtures"


def coverage(covered=True):
    count = int(covered)
    summary = {kind: {"count": int(kind in {"functions", "instantiations", "lines", "regions"}),
                      "covered": count if kind in {"functions", "instantiations", "lines", "regions"} else 0,
                      "percent": 100 if covered and kind in {"functions", "instantiations", "lines", "regions"} else 0}
               for kind in ("branches", "functions", "instantiations", "lines", "mcdc", "regions")}
    file = {"filename": "/workspace/code.rs", "branches": [], "mcdc_records": [], "expansions": [],
            "segments": [[1, 1, count, True, True, False]], "summary": summary}
    function = {"name": "function", "filenames": [file["filename"]], "count": count,
                "regions": [[1, 1, 1, 5, count, 0, 0, 0]], "branches": [], "mcdc_records": []}
    return {"type": "llvm.coverage.json.export", "version": "3.1.0",
            "data": [{"files": [file], "functions": [function], "totals": deepcopy(summary)}]}


def records(name="function", function_hash=10, values=(1,)):
    return {(name, function_hash): values}


class FixtureCase(unittest.TestCase):
    def setUp(self):
        FIXTURES.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=FIXTURES)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def file(self, name, text="data"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return artifact(path)


from matrix_test_registry import load_tests as _matrix_load_tests
globals()["load_tests"] = _matrix_load_tests
