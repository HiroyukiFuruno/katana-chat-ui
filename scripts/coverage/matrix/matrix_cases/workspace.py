"""Workspace metadata and source scope UNIT tests."""

import json
from pathlib import Path
import unittest

from artifacts import InvalidEvidence, sha256
from source_scope import workspace_sources
from test_matrix import FixtureCase


class WorkspaceMetadataTests(FixtureCase):
    def scope_plan(self, inherited=False):
        members = [f"member-{index}" for index in range(7)]
        root_manifest = "[workspace]\nmembers = " + json.dumps(members) + "\n"
        if inherited:
            root_manifest += '[workspace.package]\nversion = "0.2.3"\n'
        self.file("Cargo.toml", root_manifest)
        snapshot = {"Cargo.toml": sha256(self.root / "Cargo.toml")}
        packages = []
        for member in members:
            text = f'[package]\nname = "{member}"\nversion = "0.2.3"\n'
            if inherited:
                text = text.replace('version = "0.2.3"', "version.workspace = true")
            manifest = self.file(f"{member}/Cargo.toml", text)
            snapshot[f"{member}/Cargo.toml"] = manifest["sha256"]
            packages.append({"id": member, "name": member, "version": "0.2.3", "manifest_path": manifest["path"]})
        source = self.file("member-0/code.rs", "fn main() {}")
        snapshot["member-0/code.rs"] = source["sha256"]
        metadata = {"version": 1, "workspace_root": str(self.root), "workspace_members": members, "packages": packages}
        record = self.file("metadata.json", json.dumps(metadata))
        return {"workspace": str(self.root), "workspace_metadata": record}, snapshot

    def test_metadata_derives_all_members_and_rust_sources(self):
        plan, snapshot = self.scope_plan()
        scope = workspace_sources(plan, snapshot)
        self.assertEqual(len(scope["members"]), 7)
        self.assertEqual(scope["sources"], [str(self.root / "member-0/code.rs")])

    def test_workspace_inherited_package_version_is_resolved(self):
        plan, snapshot = self.scope_plan(inherited=True)
        self.assertEqual(len(workspace_sources(plan, snapshot)["members"]), 7)

    def test_omitted_new_cfg_source_is_not_a_valid_scope(self):
        plan, snapshot = self.scope_plan()
        self.file("member-1/new_linux_cfg.rs", "fn linux() {}")
        with self.assertRaisesRegex(InvalidEvidence, "Rust source omitted/added"):
            workspace_sources(plan, snapshot)

    def test_changed_metadata_hash_is_rejected(self):
        plan, snapshot = self.scope_plan()
        Path(plan["workspace_metadata"]["path"]).write_text("{}")
        with self.assertRaisesRegex(InvalidEvidence, "SHA mismatch"):
            workspace_sources(plan, snapshot)
