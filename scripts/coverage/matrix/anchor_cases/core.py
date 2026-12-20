"""Reviewed-anchor identity and count UNIT tests."""

from copy import deepcopy
import unittest
from pathlib import Path
from unittest.mock import patch

from artifacts import InvalidEvidence
from plan import context, validate
from reviewed_anchor import COPIED_FIELDS, load_anchor
from test_reviewed_anchor import AnchorFixtureCase


class AnchorTests(AnchorFixtureCase):
    def test_explicit_anchor_accepts_new_counts_without_tools_or_self_approval(self):
        anchor, record, plan = self.prepared()
        self.assertEqual(plan["schema"], "coverage-matrix-plan-v3")
        self.assertEqual(context(plan, record["sha256"])["source_count"], 9)
        self.assertEqual(plan["anchor"], record)
        self.assertEqual(validate(plan, record["sha256"])["data"][0]["totals"]["lines"]["count"], 1)
        self.assertEqual(anchor["expected"]["function_records"], 1)

    def test_external_anchor_sha_is_required_and_must_match(self):
        _, record, plan = self.prepared()
        for value in (None, "", "0" * 64):
            with self.subTest(value=value), self.assertRaises(InvalidEvidence):
                context(plan, value)
        Path(record["path"]).write_text("{}")
        with self.assertRaisesRegex(InvalidEvidence, "SHA mismatch"):
            context(plan, record["sha256"])

    def test_each_plan_identity_field_is_bound_to_external_anchor(self):
        _, record, plan = self.prepared()
        for field in COPIED_FIELDS:
            changed = deepcopy(plan)
            changed[field] = "changed"
            with self.subTest(field=field), self.assertRaisesRegex(InvalidEvidence, "identity differ"):
                context(changed, record["sha256"])

    def test_plan_cannot_self_authorize_a_new_anchor_sha(self):
        anchor, original, plan = self.prepared()
        anchor["expected"]["files"] += 1
        replacement = self.store(anchor, "self-proposed-anchor.json")
        plan["anchor"] = replacement
        with self.assertRaisesRegex(InvalidEvidence, "external anchor SHA mismatch"):
            context(plan, original["sha256"])

    def test_expected_counts_and_integer_totals_are_checked(self):
        original = self.make_anchor()
        for field in ("source_count", "objects", "raw_profiles", "files", "function_records"):
            anchor = deepcopy(original)
            anchor["expected"][field] += 1
            record = self.store(anchor)
            with self.subTest(field=field), self.assertRaises(InvalidEvidence):
                load_anchor(record, record["sha256"])
        for invalid in (True, -1, 2):
            anchor = deepcopy(original)
            anchor["expected"]["totals"]["lines"]["covered"] = invalid
            record = self.store(anchor)
            with self.subTest(invalid=invalid), self.assertRaises(InvalidEvidence):
                load_anchor(record, record["sha256"])
