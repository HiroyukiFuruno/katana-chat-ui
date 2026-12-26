"""UNIT GitHub primary metadata fixtures; no API/CI request or real review proof."""
from copy import deepcopy
import hashlib
import json
import unittest
from common import InvalidEvidence
from github_binding import REPOSITORY, PIN_MARKER, PR_URL, WORKFLOW, verify_transport

HEAD = "a" * 40
PREFIX = "/repos/" + REPOSITORY
PINS = {name: str(i) * 64 for i, name in enumerate(("review_receipt", "anchor", "source_snapshot", "plan"), 1)}


class UnitGitHub:
    def __init__(self):
        repo = {"id": 10, "full_name": REPOSITORY, "fork": False, "owner": {"id": 20}}
        pr = {"number": 7, "html_url": PR_URL + "7", "draft": True,
              "head": {"sha": HEAD, "repo": repo}, "base": {"repo": repo}}
        reviews = [{"id": i, "body_sha256": hashlib.sha256(("UNIT review " + str(i)).encode()).hexdigest()}
                   for i in (31, 32)]
        producers = [{"producer": name, "run_id": 40 + i, "run_attempt": 1,
                      "artifact_id": 50 + i, "archive_sha256": str(i + 5) * 64}
                     for i, name in enumerate(("mac-workspace-all-features", "native"))]
        payload = {"schema": "root-coverage-transport-v2", "repository": REPOSITORY, "pr": 7,
                   "candidate_head": HEAD, "pins": PINS, "reviews": reviews, "producers": producers}
        self.data = {PREFIX: repo, PREFIX + "/pulls/7": pr,
            PREFIX + "/issues/comments/8": {"id": 8, "user": {"id": 20},
                "issue_url": "https://api.github.com" + PREFIX + "/issues/7",
                "body": PIN_MARKER + json.dumps(payload)}}
        for r in reviews:
            self.data[PREFIX + "/pulls/7/reviews/" + str(r["id"])] = {
                "id": r["id"], "commit_id": HEAD, "body": "UNIT review " + str(r["id"]),
                "submitted_at": "2026-11-20T00:00:00Z", "state": "COMMENTED"}
        for p in producers:
            self.data[PREFIX + "/actions/runs/" + str(p["run_id"])] = {
                "id": p["run_id"], "repository": repo, "head_repository": repo, "head_sha": HEAD,
                "event": "pull_request", "path": WORKFLOW, "status": "completed", "conclusion": "success",
                "run_attempt": 1, "pull_requests": [pr]}
            self.data[PREFIX + "/actions/artifacts/" + str(p["artifact_id"])] = {
                "id": p["artifact_id"], "name": p["producer"] + "-" + HEAD + "-attempt-1", "expired": False,
                "size_in_bytes": 1, "digest": "sha256:" + p["archive_sha256"],
                "workflow_run": {"id": p["run_id"], "repository_id": 10, "head_repository_id": 10,
                                 "head_sha": HEAD}}

    def get(self, endpoint):
        return deepcopy(self.data[endpoint])


class GitHubBindingTests(unittest.TestCase):
    def verify(self, client):
        return verify_transport(client, 8, HEAD, PINS)

    def test_unit_primary_metadata_all_corresponds(self):
        result = self.verify(UnitGitHub())
        self.assertFalse(result["formal_admission"])
        self.assertEqual(result["external_pins"], PINS)

    def test_wrong_repository_pr_head_and_pin_publisher_rejected(self):
        changes = [(PREFIX, ("full_name",), "other/repo"),
            (PREFIX + "/pulls/7", ("number",), 8),
            (PREFIX + "/pulls/7", ("head", "sha"), "b" * 40),
            (PREFIX + "/issues/comments/8", ("user", "id"), 999),
            (PREFIX + "/issues/comments/8", ("issue_url",), "https://api.github.com" + PREFIX + "/issues/9")]
        self.assert_changes(changes)

    def test_previous_repository_owner_is_rejected(self):
        client = UnitGitHub()
        client.data[PREFIX]["full_name"] = "HiroyukiFuruno/katana-chat-ui"
        with self.assertRaises(InvalidEvidence):
            self.verify(client)

    def test_wrong_run_repository_head_workflow_attempt_event_rejected(self):
        path = PREFIX + "/actions/runs/40"
        changes = [(path, keys, value) for keys, value in [
            (("id",), 41), (("repository", "id"), 999), (("head_sha",), "b" * 40),
            (("path",), ".github/workflows/other.yml"), (("run_attempt",), 2),
            (("event",), "push"), (("conclusion",), "failure"), (("pull_requests",), [])]]
        self.assert_changes(changes)

    def test_wrong_artifact_id_run_head_digest_expired_rejected(self):
        path = PREFIX + "/actions/artifacts/50"
        changes = [(path, keys, value) for keys, value in [
            (("id",), 51), (("workflow_run", "id"), 41), (("workflow_run", "head_sha"), "b" * 40),
            (("workflow_run", "repository_id"), 999), (("digest",), "sha256:" + "0" * 64),
            (("expired",), True), (("name",), "native-" + HEAD)]]
        self.assert_changes(changes)

    def test_cloud_review_must_be_submitted_unchanged_on_exact_head(self):
        path = PREFIX + "/pulls/7/reviews/31"
        self.assert_changes([(path, ("commit_id",), "b" * 40), (path, ("state",), "PENDING"),
                             (path, ("body",), "different review")])

    def test_old_attempt_artifact_name_cannot_match_latest_success_attempt(self):
        client = UnitGitHub()
        comment = client.data[PREFIX + "/issues/comments/8"]
        payload = json.loads(comment["body"][len(PIN_MARKER):])
        payload["producers"][0]["run_attempt"] = 2
        comment["body"] = PIN_MARKER + json.dumps(payload)
        client.data[PREFIX + "/actions/runs/40"]["run_attempt"] = 2
        # 同じrun/headでもold artifact名はattempt1のまま。架空のAPI attempt fieldは足さない。
        with self.assertRaises(InvalidEvidence):
            self.verify(client)

    def test_pin_handoff_mismatch_and_mac_only_rejected(self):
        for key in ("pins", "producers", "repository", "candidate_head"):
            client = UnitGitHub()
            comment = client.data[PREFIX + "/issues/comments/8"]
            payload = json.loads(comment["body"][len(PIN_MARKER):])
            if key == "pins":
                payload[key]["plan"] = "0" * 64
            elif key == "producers":
                payload[key] = payload[key][:1]
            else:
                payload[key] = "wrong"
            comment["body"] = PIN_MARKER + json.dumps(payload)
            with self.subTest(key=key), self.assertRaises(InvalidEvidence):
                self.verify(client)

    def assert_changes(self, changes):
        for endpoint, keys, value in changes:
            client = UnitGitHub()
            target = client.data[endpoint]
            for key in keys[:-1]:
                target = target[key]
            target[keys[-1]] = value
            with self.subTest(endpoint=endpoint, keys=keys), self.assertRaises(InvalidEvidence):
                self.verify(client)
