"""PR ごとの macOS UI 検査結果と再検証条件。"""
from contextlib import chdir
from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
import tomllib
from unittest import TestCase
from unittest.mock import patch

from scripts.verification.records import digest, source_identity
from scripts.verification.test_support import CheckoutCase
from scripts.hooks import mac_ui, mac_receipt


class ToolchainTests(TestCase):
    def test_capture_and_aggregate_preinstall_every_required_component(self):
        root = Path(__file__).resolve().parents[2]
        config = tomllib.loads((root / "rust-toolchain.toml").read_text())["toolchain"]
        coverage = ".github/actions/coverage-toolchain"
        workflow = (root / ".github/workflows/ci.yml").read_text()
        producer = workflow.split("\n  mac-workspace-all-features:", 1)[1].split("\n  native:", 1)[0]
        aggregate = workflow.split("\n  coverage:", 1)[1].split("\n  ui-harness:", 1)[0]
        tools = (root / ".github/actions/coverage-mac-tools/action.yml").read_text()
        self.assertIn("uses: ./.github/actions/coverage-mac-tools", producer)
        for steps in (tools, aggregate):
            self.assertIn(f"uses: ./{coverage}\n", steps)
        setup = (root / coverage / "action.yml").read_text().splitlines()
        self.assertIn("toolchain: " + config["channel"], [line.strip() for line in setup])
        components, = [line.partition(":")[2] for line in setup if line.strip().startswith("components:")]
        self.assertEqual({item.strip() for item in components.split(",")},
                         {"llvm-tools-preview", *config["components"]})

    def test_fresh_local_toolchain_includes_quality_tools(self):
        root = Path(__file__).resolve().parents[2]
        config = tomllib.loads((root / "rust-toolchain.toml").read_text())["toolchain"]
        self.assertLessEqual({"rustfmt", "clippy"}, set(config.get("components", [])))

    def test_local_channel_matches_mac_receipt_and_ui_setup(self):
        root = Path(__file__).resolve().parents[2]
        channel = tomllib.loads((root / "rust-toolchain.toml").read_text())["toolchain"]["channel"]
        expected = mac_ui.expected_payload(1, "base", "head", "tree")
        self.assertEqual(channel, expected["rust"])
        setup = (root / ".github/actions/rust-test-setup/action.yml").read_text().splitlines()
        self.assertIn(f"- uses: dtolnay/rust-toolchain@{channel}", [line.strip() for line in setup])


class ReceiptTests(CheckoutCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {k: v for k, v in os.environ.items()
                                                  if not k.startswith('GIT_')}, clear=True))
        super().setUp()
        self.enterContext(chdir(self.root))
        self.enterContext(patch.object(mac_receipt, 'ROOT', self.root))
        self.folder = self.root / 'tmp/verification/managed-runs/123-4'
        self.folder.mkdir(parents=True)
        self.runfile = self.folder / 'run.json'
        self.log = self.folder / 'phase-0.log'
        self.log.write_text('private stderr and operator name')
        self.image = self.folder / 'chat.png'
        self.image.write_bytes(b'image')
        self.enterContext(patch.object(mac_ui, 'EXAMPLES', self.folder / 'examples'))
        self.enterContext(patch('platform.mac_ver', return_value=('27.2', (), 'arm64')))
        mac_ui.EXAMPLES.mkdir()
        request = dict(output_name='chat.png', baseline_sha256=digest(self.image),
                       baseline_sha256_macos26_arm64='a'*64)
        (mac_ui.EXAMPLES / 'chat.json').write_text(json.dumps(request))
        row = dict(original='/target/harness-screenshots/chat.png', saved=str(self.image),
                   sha256=digest(self.image))
        (self.folder / 'target-evidence.json').write_text(json.dumps([row]))
        source = source_identity(self.root)
        command = ['just', 'VERSION=0.3.1', '_release-verify']
        phase = dict(argv=command, exit=0, signals=[], descendants_active=False)
        self.run = dict(schema='kcu-verification-run-v1', state='finished', root=str(self.root),
                        run_id='123-4', source_before=source, source_after=source, exit=0,
                        plan=[command], phases=[phase], command_exit=0, evidence_saved=True,
                        target={'path': '/target'})
        self.runfile.write_text(json.dumps(self.run))
        repo = dict(full_name=mac_ui.REPO, owner=dict(id=12), fork=False)
        ref = dict(sha=source['head'], repo=repo)
        self.pr = dict(head=ref, base=ref, state='open', number=14)
        self.event = dict(repository=repo, number=14, pull_request=self.pr)
        with patch('platform.system', return_value='Darwin'), patch('platform.machine', return_value='arm64'):
            mac_receipt.record(self.folder, self.root)
        self.body = mac_receipt.prepare(self.folder, 14, self.pr)
        stamp = datetime.now(timezone.utc).isoformat()
        self.comment = dict(id=44, user=dict(id=12, type='User'), body=self.body,
                            created_at=stamp, updated_at=stamp)
        self.expected = mac_ui.expected_payload(14, ref['sha'], ref['sha'], mac_ui.git('rev-parse', 'HEAD^{tree}'))

    def test_matching_receipt_hides_private_details_and_checks_live_state(self):
        self.assertNotIn(str(self.root), self.body)
        self.assertNotIn('private stderr', self.body)
        for last, live, expected in [
            (self.comment, self.pr, True), (dict(self.comment, body=''), self.pr, False),
            (self.comment, dict(self.pr, head={'sha': 'a'*40}), False),
            (self.comment, dict(self.pr, state='closed'), False)
        ]:
            with patch.object(mac_ui, 'api', side_effect=[[self.comment], live, [last]]):
                self.assertEqual(mac_ui.reusable(self.event), expected)

    def test_missing_superseded_untrusted_or_modified(self):
        for comments in ([], [dict(self.comment, user=dict(id=22))],
                          [self.comment, dict(self.comment, id=45, body=mac_ui.MARKER + '{}')]):
            with patch.object(mac_ui, 'api', return_value=comments):
                self.assertFalse(mac_ui.reusable(self.event))
        for change in (dict(updated_at='edited'), dict(user=dict(id=12, type='Bot')),
                       dict(body=self.body.replace('{"arch"', '{"pr":14,"arch"'))):
            self.assertFalse(mac_ui.valid(dict(self.comment, **change), 12, self.expected, time.time()))

    def test_github_readback_ignores_display_fields_only(self):
        listed = dict(self.comment, user=dict(self.comment['user'], avatar_url='a'),
                      performed_via_github_app={'client_id': 'list-only'})
        refreshed = dict(self.comment, user=dict(self.comment['user'], avatar_url='b'), pin=None)
        for change, ok in [({}, True), ({'id': 45}, False), ({'updated_at': 'edited'}, False),
                           ({'user': {'type': 'User', 'id': 13}}, False),
                           ({'body': self.body + ' '}, False)]:
            with self.subTest(change=change), patch.object(
                    mac_ui, 'api', side_effect=[[listed], self.pr, [dict(refreshed, **change)]]):
                self.assertEqual(mac_ui.reusable(self.event), ok)
        for last in ([], [listed, dict(listed, id=45, body=mac_ui.MARKER + '{}')]):
            with patch.object(mac_ui, 'api', side_effect=[[listed], self.pr, last]):
                self.assertFalse(mac_ui.reusable(self.event))

    def test_scope_revision_result_and_age_are_mandatory(self):
        data = json.loads(self.body[len(mac_ui.MARKER):])
        for field, value in [('checks', []), ('head', 'f'*40), ('pr', 15), ('tree', 'e'*40),
                             ('base', 'c'*40), ('arch', 'x86_64'), ('os', 'Linux'),
                             ('outcome', 'failure'), ('rust', 'other'), ('completed', 1),
                             ('completed', int(time.time()+600)), ('log_sha256', 'invalid'),
                             ('macos_major', 26), ('images', {}), ('images', {'chat.png': 'a'*64})]:
            body = mac_ui.MARKER + json.dumps(dict(data, **{field: value}))
            with self.subTest(field=field):
                self.assertFalse(mac_ui.valid(dict(self.comment, body=body), 12, self.expected, time.time()))

    def test_cannot_submit_changed_image_or_empty_baseline(self):
        self.image.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            mac_receipt.prepare(self.folder, 14, self.pr)
        with patch.object(mac_ui, 'EXAMPLES', self.folder / 'empty'):
            self.assertFalse(mac_ui.valid(self.comment, 12, self.expected, time.time()))

    def test_cannot_submit_changed_logs_failed_or_interrupted_commands(self):
        self.log.write_text('modified')
        with self.assertRaises(ValueError):
            mac_receipt.prepare(self.folder, 14, self.pr)
        for change in ({'exit': 1}, {'signals': [15]}, {'descendants_active': True}, {'argv': ['true']}):
            bad = deepcopy(self.run)
            bad['phases'][0].update(change)
            self.runfile.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                mac_receipt.record(self.folder, self.root)
