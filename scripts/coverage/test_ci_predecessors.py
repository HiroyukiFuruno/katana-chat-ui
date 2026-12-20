"""CI scope must not admit a partial aggregate."""
import json
import unittest

from ci_predecessors import predecessors
from common import InvalidEvidence


class PredecessorTests(unittest.TestCase):
    def setUp(self):
        names = ("lint", "ast-lint", "test", "ui-harness", "native-ui-matrix",
                 "mac-workspace-all-features", "native")
        self.required = {name: {"result": "success", "outputs": {}} for name in names}
        self.scope = {"result": "success", "outputs": {"scope": "full"}}

    def check(self, **updates):
        return predecessors(json.dumps({**self.required, "validation-scope": self.scope, **updates}).encode())

    def test_complete_run_retains_all_outputs(self):
        self.required["native"]["outputs"]["artifact_id"] = "123"
        self.assertEqual(self.check(), self.required)

    def test_skipped_or_failed_checks_are_rejected(self):
        for name in (*self.required, "validation-scope"):
            for result in ("skipped", "failure", "cancelled"):
                with self.subTest(name=name, result=result), self.assertRaises(InvalidEvidence):
                    self.check(**{name: {"result": result}})

    def test_documentation_cannot_issue_coverage_evidence(self):
        for scope in ("documentation", "", "unknown"):
            self.scope["outputs"]["scope"] = scope
            with self.assertRaises(InvalidEvidence):
                self.check()

    def test_exact_job_set_is_required(self):
        with self.assertRaises(InvalidEvidence):
            self.check(extra={"result": "success"})
        del self.required["test"]
        with self.assertRaises(InvalidEvidence):
            self.check()
