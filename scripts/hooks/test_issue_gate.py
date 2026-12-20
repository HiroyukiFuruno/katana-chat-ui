from __future__ import annotations

import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_issue_gate_dependency import IssueGateDependencyTests
from test_issue_gate_dependency_extra import IssueGateDependencyExtraTests
from test_issue_gate_dispatch import IssueGateDispatchTests


if __name__ == "__main__":
    unittest.main()
