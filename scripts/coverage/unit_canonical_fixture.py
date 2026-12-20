"""UNIT-only objects, raw profiles and LLVM JSON; never actual coverage evidence."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from common import LOCKS, MEMBERS, PRODUCERS, FIXTURE
from artifacts import artifact
from io_paths import CanonicalIO
from plan import COMPILER
from reviewed_anchor import integer_totals
from test_matrix import coverage


class UnitFixture:
    def __init__(self, root, relocate=True, counter=1):
        self.counter = counter
        self.home = Path(root)
        self.origin = self.home / "canonical-origin"
        self.physical = self.home / "physical-relocated"
        self.origin.mkdir()
        self.workspace = self.origin / "workspace"
        members = sorted(MEMBERS)
        snapshot, manifests, packages = {}, [], []
        self.file("workspace/Cargo.toml", '[workspace]\nmembers = ' + json.dumps(members) + '\n')
        snapshot["Cargo.toml"] = artifact(self.workspace / "Cargo.toml")["sha256"]
        for index, member in enumerate(members):
            record = self.file("workspace/" + member + "/Cargo.toml",
                               '[package]\nname = "unit-' + str(index) + '"\nversion = "0.2.3"\n')
            manifests.append(record)
            packages.append({"id": "unit-" + str(index), "name": "unit-" + str(index),
                             "version": "0.2.3", "manifest_path": record["path"]})
            snapshot[member + "/Cargo.toml"] = record["sha256"]
            record = self.file("workspace/" + member + "/src/code.rs", "fn unit_only() {}")
            snapshot[member + "/src/code.rs"] = record["sha256"]
        for name in sorted(LOCKS | {FIXTURE, "scripts/coverage/native/run.py"}):
            record = self.file("workspace/" + name, '{"UNIT":true}' if name.endswith('.json') else "UNIT only")
            snapshot[name] = record["sha256"]
        from native_roles import ROLE_NAMES,spec,role_sources,focus_paths
        for role in ROLE_NAMES:
            row=spec(role)
            for relative in (row['manifest'],*role_sources(role)):
                if relative in snapshot:continue
                body='[package]\nname = "manual-host-floem"\nversion = "0.0.0"\n[workspace]\n' if relative.endswith('Cargo.toml') else '// UNIT native source only\n'
                snapshot[relative]=self.file('workspace/'+relative,body)['sha256']
        for path in focus_paths().values():
            if not path.startswith('/workspace/scripts/'):continue
            relative=path[len('/workspace/'):]
            snapshot[relative]=self.file('workspace/'+relative,'# UNIT focus driver; never executed')['sha256']
        snapshot['scripts/coverage/native/Dockerfile']=self.file('workspace/scripts/coverage/native/Dockerfile','# UNIT Dockerfile; never built')['sha256']
        from native_stages import FETCH_MANIFESTS,FETCH_SCRIPT,fetch_script
        for manifest in FETCH_MANIFESTS:
            if manifest not in snapshot:
                snapshot[manifest]=self.file('workspace/'+manifest,'[package]\nname="UNIT-fetch"\nversion="0.0.0"\n[workspace]\n')['sha256']
        snapshot[FETCH_SCRIPT]=self.file('workspace/'+FETCH_SCRIPT,fetch_script())['sha256']
        self.snapshot = snapshot
        source = self.file("source.json", snapshot)
        metadata = self.file("metadata.json", {"version": 1, "workspace_root": str(self.workspace),
            "workspace_members": [package["id"] for package in packages], "packages": packages})
        tools = {name: self.file("tools/" + name.replace('_', '-'), "UNIT tool, never executed")
                 for name in ("llvm_cov", "llvm_profdata")}
        objects = [self.file("capture/objects/mac", "UNIT mac object")]
        raws = [self.file("capture/profiles/mac.profraw", "UNIT_PROFILE:" + str(self.counter))]
        indexed = self.file("capture/profiles/mac.profdata", "UNIT_PROFILE:" + str(self.counter))
        self.source_name = str(self.workspace / members[0] / "src/code.rs")
        self.baseline = self.export(counter)
        baseline = self.file("baseline.json", self.baseline)
        rows = [{"original": str(self.origin / "target" / Path(record["path"]).name),
                 "saved": record["path"], "sha256": record["sha256"]} for record in objects + raws + [indexed]]
        capture = self.file("capture.json", {"objects": 1, "raw_profiles": 1, "files": rows,
            "source_snapshot": source["path"], "original_export_argv": [tools["llvm_cov"]["path"], "export",
              "-object", rows[0]["original"], "-ignore-filename-regex", "^/UNIT-ignored/"]})
        self.anchor = {"schema": "coverage-matrix-anchor-v1", "scope": "workspace/all-features",
            "workspace": str(self.workspace), "workspace_manifest": artifact(self.workspace / "Cargo.toml"),
            "workspace_manifests": manifests, "workspace_metadata": metadata, "source_snapshot": source,
            "baseline": {"capture": capture, "json": baseline}, "compiler": COMPILER, "tools": tools,
            "tool_versions": {name: "UNIT LLVM 23.1.5-rust-1.100.1-stable\n" for name in tools},
            "ignore_filename_regex": "^/UNIT-ignored/", "review_evidence": self.file("review.md", "UNIT review"),
            "evidence": [self.file("run.json", {"UNIT": True})],
            "expected": {"source_count": len(snapshot), "objects": 1, "raw_profiles": 1,
                         "auxiliary_profiles": 1, "files": 1, "function_records": 1,
                         "totals": integer_totals(self.baseline["data"][0])}}
        self.anchor_record = self.file("anchor.json", self.anchor)
        from reviewed_anchor import COPIED_FIELDS
        mac = {"id": PRODUCERS[0], "kind": "baseline", "objects": objects, "profiles": raws,
            "auxiliary_profiles": [indexed], "profile_roots": [str(self.origin / "capture/profiles")],
            "source_snapshot_sha256": source["sha256"], "compiler": COMPILER, "evidence": capture}
        self.plan = {name: self.anchor[name] for name in COPIED_FIELDS}
        self.plan.update(schema="coverage-matrix-plan-v3", anchor=self.anchor_record,
                         expected_producers=list(PRODUCERS), producers=[mac, self.native(source)])
        self.plan_record = self.file("plan.json", self.plan)
        self.initial = {str(f.relative_to(self.origin)): hashlib.sha256(f.read_bytes()).hexdigest()
                        for f in self.origin.rglob('*') if f.is_file()}
        if relocate:
            self.origin.rename(self.physical)
        else:
            self.physical = self.origin
        infrastructure = Path(__file__).resolve().parent / "matrix"
        self.io = CanonicalIO([str(self.origin), "/UNIT-collector-infra"],
                              {str(self.origin): str(self.physical), "/UNIT-collector-infra": str(infrastructure)})
        self.invocations = []

    def file(self, name, value):
        path = self.origin / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value) if not isinstance(value, str) else value)
        return artifact(path)

    def export(self, count):
        value = coverage(bool(count))
        value["data"][0]["files"][0]["filename"] = self.source_name
        value["data"][0]["files"][0]["segments"][0][2] = count
        value["data"][0]["functions"][0].update(filenames=[self.source_name], count=count)
        value["data"][0]["functions"][0]["regions"][0][4] = count
        value["cargo_llvm_cov"] = {"version": "0.9.4", "manifest_path": str(self.workspace / "Cargo.toml")}
        return value

    def native(self, source):
        from unit_native_roles import native_fixture
        producer = native_fixture(self,source)
        if self.__class__.__name__ == 'SelectedFixture':
            return producer
        receipts = [self.file('native/native-volume-result.json',
                              {'schema': 'kcu-native-volumes-v1', 'cohort': '123-1',
                               'created': [], 'removed': [], 'state': 'finished'}),
                    self.file('native/native-artifacts-saved.json', [])]
        manifest_path = self.origin / 'native/run-manifest.json'
        manifest = json.loads(manifest_path.read_text())
        manifest['evidence'].extend(receipts)
        manifest_record = self.file('native/run-manifest.json', manifest)
        producer['evidence'] = [manifest_record]
        return producer

    def unit_llvm(self, argv, stdout=None, stderr=None, **kwargs):
        """Write only UNIT fixtures through the actual wrapper's physical argv."""
        argv = list(map(str, argv)); self.invocations.append(argv)
        assert any(argv[0].startswith(prefix) for prefix in getattr(self,"unit_tool_prefixes",[str(self.physical / "tools")]))
        if argv[1:] == ["--version"]:
            stdout.write(b"UNIT LLVM 23.1.5-rust-1.100.1-stable\n")
        elif argv[1] == "merge":
            index = argv.index("--output")
            count = sum(int(Path(path).read_text().split(':')[1]) for path in argv[index + 2:])
            Path(argv[index + 1]).write_text("UNIT_PROFILE:" + str(count))
        elif argv[1] == "show":
            count = int(Path(argv[-1]).read_text().split(':')[1])
            stdout.write(("function\n# Func Hash:\n10\n# Num Counters:\n1\n# Counter Values:\n" + str(count) + "\n").encode())
        elif argv[1] == "export":
            profile = [a.split('=', 1)[1] for a in argv if a.startswith('--instr-profile=')]
            count = int(Path(profile[0]).read_text().split(':')[1]) if profile else 0
            stdout.write(json.dumps(self.export(count)).encode())
        else:
            raise AssertionError("unknown UNIT command")
        return subprocess.CompletedProcess(argv, 0)

    def assert_original_bytes(self, test):
        current = {str(f.relative_to(self.physical)): hashlib.sha256(f.read_bytes()).hexdigest()
                   for f in self.physical.rglob('*') if f.is_file() and str(f.relative_to(self.physical)) in self.initial}
        test.assertEqual(current, self.initial)
