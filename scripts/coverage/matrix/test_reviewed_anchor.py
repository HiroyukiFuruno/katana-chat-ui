"""Shared fixtures for reviewed-anchor UNIT tests."""

import json
from pathlib import Path
import unittest
from unittest.mock import patch

from artifacts import artifact
from coverage_data import document
from plan import COMPILER, prepare_reviewed
from reviewed_anchor import integer_totals
from test_matrix import FixtureCase, coverage


class AnchorFixtureCase(FixtureCase):
    def make_anchor(self):
        members = [f"member-{index}" for index in range(7)]
        workspace = self.root / "workspace"
        workspace.mkdir()
        root_manifest = self.file("workspace/Cargo.toml", "[workspace]\nmembers = " + json.dumps(members))
        snapshot = {"Cargo.toml": root_manifest["sha256"]}
        manifests, packages = [], []
        for member in members:
            record = self.file(f"workspace/{member}/Cargo.toml",
                               f'[package]\nname = "{member}"\nversion = "0.2.3"\n')
            manifests.append(record)
            snapshot[f"{member}/Cargo.toml"] = record["sha256"]
            packages.append({"id": member, "name": member, "version": "0.2.3", "manifest_path": record["path"]})
        source = self.file("workspace/member-0/code.rs", "fn code() {}")
        snapshot["member-0/code.rs"] = source["sha256"]
        snapshot_record = self.file("snapshot.json", json.dumps(snapshot))
        metadata = self.file("metadata.json", json.dumps({"version": 1, "workspace_root": str(workspace),
                                                         "workspace_members": members, "packages": packages}))
        obj = self.file("capture/objects/app", "UNIT ONLY fake object")
        raw = self.file("capture/profiles/app.profraw", "UNIT ONLY fake raw")
        indexed = self.file("capture/profiles/original.profdata", "UNIT ONLY fake indexed")
        cov = self.file("tools/llvm-cov", "UNIT ONLY tool, never executed")
        profdata = self.file("tools/llvm-profdata", "UNIT ONLY tool, never executed")
        baseline = coverage()
        filename = source["path"]
        baseline["data"][0]["files"][0]["filename"] = filename
        baseline["data"][0]["functions"][0]["filenames"] = [filename]
        baseline["cargo_llvm_cov"] = {"version": "0.9.4", "manifest_path": root_manifest["path"]}
        baseline_record = self.file("baseline.json", json.dumps(baseline))
        original_object = str(self.root / "original-target/app")
        rows = []
        for original, saved in ((original_object, obj),
                                (str(self.root / "original-target/app.profraw"), raw),
                                (str(self.root / "original-target/original.profdata"), indexed)):
            rows.append({"original": original, "saved": saved["path"], "sha256": saved["sha256"]})
        capture = {"objects": 1, "raw_profiles": 1, "files": rows,
                   "source_snapshot": snapshot_record["path"],
                   "original_export_argv": [cov["path"], "export", "-object", original_object,
                                            "-ignore-filename-regex", "^/ignored/"]}
        capture_record = self.file("capture.json", json.dumps(capture))
        review = self.file("root-review.md", "UNIT ONLY, NOT ACTUAL ROOT REVIEW OR RELEASE EVIDENCE")
        run = self.file("run-evidence.json", '{"unit_fixture":true}')
        anchor = {"schema": "coverage-matrix-anchor-v1", "scope": "workspace/all-features",
                  "workspace": str(workspace), "workspace_manifest": root_manifest,
                  "workspace_manifests": manifests, "workspace_metadata": metadata,
                  "source_snapshot": snapshot_record,
                  "baseline": {"capture": capture_record, "json": baseline_record},
                  "compiler": COMPILER, "tools": {"llvm_cov": cov, "llvm_profdata": profdata},
                  "tool_versions": {name: "UNIT fixture LLVM 23.1.5-rust-1.100.1-stable"
                                    for name in ("llvm_cov", "llvm_profdata")},
                  "ignore_filename_regex": "^/ignored/", "review_evidence": review, "evidence": [run],
                  "expected": {"source_count": len(snapshot), "objects": 1, "raw_profiles": 1,
                               "auxiliary_profiles": 1, "files": 1, "function_records": 1,
                               "totals": integer_totals(document(baseline))}}
        return anchor

    def store(self, value, name="anchor.json"):
        return self.file(name, json.dumps(value))

    def prepared(self):
        anchor = self.make_anchor()
        record = self.store(anchor)
        with patch("subprocess.run") as subprocess_run:
            plan = prepare_reviewed(record["path"], record["sha256"])
        subprocess_run.assert_not_called()
        return anchor, record, plan


# 既存のnative UNIT consumerが使うfixture生成APIだけを互換維持する。
AnchorTests = AnchorFixtureCase

from anchor_test_registry import load_tests as _anchor_load_tests
globals()["load_tests"] = _anchor_load_tests
