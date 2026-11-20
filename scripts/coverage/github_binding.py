"""Read-only primary metadata verification; does not grant formal admission."""
import hashlib
import json
import re
import urllib.request
import urllib.parse
from common import require

REPOSITORY = "HiroyukiFuruno/katana-chat-ui"
API = "https://api.github.com"
PR_URL = "https://github.com/" + REPOSITORY + "/pull/"
PIN_MARKER = "KCU-COVERAGE-PINS-V2\n"
PRODUCERS = {"mac-workspace-all-features", "native"}
WORKFLOW = ".github/workflows/coverage-matrix-candidate.yml"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, target):
        return None


class GitHubReadClient:
    def __init__(self, token):
        require(isinstance(token, str) and bool(token), "read-only API credential absent")
        self.token = token

    def jobs_page(self, endpoint, page):
        require(re.fullmatch(r"/repos/" + re.escape(REPOSITORY) + r"/actions/runs/[1-9][0-9]*/attempts/[1-9][0-9]*/jobs", endpoint), "bad attempt jobs endpoint")
        require(type(page) is int and 1 <= page <= 100, "invalid jobs page")
        return self._request(endpoint + "?per_page=100&page=" + str(page))

    def get(self, endpoint):
        prefix = "/repos/" + REPOSITORY
        require(endpoint.startswith(prefix + "/") or endpoint == prefix, "foreign API repository")
        require(not any(c in endpoint for c in ("?", "#", "..", "\\")), "ambiguous API endpoint")
        return self._request(endpoint)

    def _request(self, endpoint):
        request = urllib.request.Request(API + endpoint, headers={
            "Accept": "application/vnd.github+json", "Authorization": "Bearer " + self.token,
            "X-GitHub-Api-Version": "2022-11-28"}, method="GET")
        with urllib.request.build_opener(NoRedirect).open(request, timeout=30) as response:
            require(response.status == 200 and response.url == API + endpoint, "unexpected API response")
            from safe_bundle import unique_json
            body=response.read(16*1024*1024+1)
            require(len(body)<=16*1024*1024,'primary metadata size limit')
            return unique_json(body)


def positive_id(value):
    require(type(value) is int and value > 0, "invalid primary metadata ID")
    return value


def digest(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value), "SHA256 absent")
    return value


def _verify_transport(client, comment_id, expected_head, local_pins, schema):
    prefix = "/repos/" + REPOSITORY
    repo = client.get(prefix)
    require(repo["full_name"] == REPOSITORY and repo["fork"] is False, "wrong repository")
    repo_id, owner_id = positive_id(repo["id"]), positive_id(repo["owner"]["id"])
    comment = client.get(prefix + "/issues/comments/" + str(positive_id(comment_id)))
    # 既存Root agentのPR証跡だけを運ぶ。Actions tokenへowner資格を渡さない。
    require(comment["id"] == comment_id and comment["user"]["id"] == owner_id,
            "pin publisher is not the repository Root identity")
    body = comment["body"]
    require(body.startswith(PIN_MARKER), "missing Root pin transport marker")
    from safe_bundle import unique_json
    payload = unique_json(body[len(PIN_MARKER):].encode())
    fields = {"schema", "repository", "pr", "candidate_head", "pins", "reviews", "producers"}
    if schema in {"root-coverage-transport-v4","root-coverage-transport-v5","root-coverage-transport-v6"}:fields |= {"documents", "canonical_roots"}
    if schema in {"root-coverage-transport-v5","root-coverage-transport-v5-draft","root-coverage-transport-v6","root-coverage-transport-v6-draft"}:fields.add("bootstrap")
    require(set(payload) == fields and payload["schema"] == schema, "bad transport schema")
    require(payload["repository"] == REPOSITORY and payload["candidate_head"] == expected_head,
            "transport repo/head mismatch")
    require(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", expected_head), "exact candidate commit required")
    number = positive_id(payload["pr"])
    require(comment["issue_url"] == API + prefix + "/issues/" + str(number), "comment is on a different PR")
    require(set(local_pins) == {"review_receipt", "anchor", "source_snapshot", "plan"}, "missing external pins")
    require(payload["pins"] == local_pins, "Root external pin handoff differs")
    for sha in local_pins.values():
        digest(sha)
    pr = client.get(prefix + "/pulls/" + str(number))
    require(pr["number"] == number and pr["html_url"] == PR_URL + str(number), "wrong PR metadata")
    require(pr["head"]["repo"]["id"] == repo_id and pr["head"]["repo"]["full_name"] == REPOSITORY
            and pr["base"]["repo"]["id"] == repo_id and pr["head"]["sha"] == expected_head,
            "PR is not the exact same-repo candidate")
    review_ids = []
    require(len(payload["reviews"]) == 2, "existing two cloud reviews required")
    for record in payload["reviews"]:
        rid = positive_id(record["id"])
        require(rid not in review_ids, "duplicate cloud review")
        review_ids.append(rid)
        review = client.get(prefix + "/pulls/" + str(number) + "/reviews/" + str(rid))
        require(review["id"] == rid and review["commit_id"] == expected_head and review["submitted_at"]
                and review["state"] not in {"PENDING", "DISMISSED"}, "cloud review is not on candidate")
        require(hashlib.sha256(review["body"].encode()).hexdigest() == digest(record["body_sha256"]),
                "cloud review evidence changed")
    bootstrap=None
    if schema in {'root-coverage-transport-v5','root-coverage-transport-v5-draft','root-coverage-transport-v6','root-coverage-transport-v6-draft'}:
        from native_bootstrap import verify_bootstrap
        reference=payload['bootstrap']
        require(set(reference)=={'comment_id','body_sha256'},'pre-native bootstrap reference absent')
        bootstrap=verify_bootstrap(client,positive_id(reference['comment_id']),expected_head)
        require(bootstrap['comment_body_sha256']==digest(reference['body_sha256']) and bootstrap['pr']==number
            and bootstrap['pins']=={name:local_pins[name] for name in ('anchor','source_snapshot')},'final/pre-native Root pin association differs')
        require(next(record for record in payload['producers'] if record['producer']=='mac-workspace-all-features')==bootstrap['mac_producer_record'],
                'final Mac artifact differs from the pre-native Root review')
    producers = payload["producers"]
    require({record["producer"] for record in producers} == PRODUCERS and len(producers) == 2,
            "Mac and native transport both required")
    for record in producers:
        verify_producer(client, prefix, repo_id, pr, expected_head, record, schema, bootstrap=bootstrap)
    return {"schema": "github-primary-binding-v2", "repository": REPOSITORY, "pr": number,
            "candidate_head": expected_head, "comment_id": comment_id,
            "comment_body_sha256": hashlib.sha256(body.encode()).hexdigest(),
            "external_pins": dict(local_pins), "formal_admission": False,
            "artifact_attempt_binding_complete": False, **({"bootstrap":bootstrap} if bootstrap is not None else {})}


def verify_producer(client, prefix, repo_id, pr, head, record, schema="root-coverage-transport-v2", *, bootstrap=None):
    run_id, aid = positive_id(record["run_id"]), positive_id(record["artifact_id"])
    positive_id(record["run_attempt"])
    run = client.get(prefix + "/actions/runs/" + str(run_id))
    positive_id(run["run_attempt"])
    require(run["id"] == run_id and run["repository"]["id"] == repo_id
            and run["repository"]["full_name"] == REPOSITORY and run["head_repository"]["id"] == repo_id,
            "wrong producer repository/run")
    native_dispatch=(schema in {'root-coverage-transport-v5','root-coverage-transport-v5-draft','root-coverage-transport-v6','root-coverage-transport-v6-draft'} and record['producer']=='native')
    require(not native_dispatch or (bootstrap is not None and bootstrap['candidate_head']==head and bootstrap['pr']==pr['number']),
            'native dispatch requires independently verified pre-native Root pins')
    measurement=record['producer']=='mac-workspace-all-features' and schema in {'root-coverage-transport-v6','root-coverage-transport-v6-draft'}
    require(run["head_sha"] == head and run["event"] == ('workflow_dispatch' if native_dispatch else 'pull_request')
            and run["path"] == WORKFLOW and run["status"] == "completed"
            and run["conclusion"] in ({"success","failure"} if measurement else {"success"}) and run["run_attempt"] == record["run_attempt"],
            "producer head/workflow/attempt is not the reviewed completed candidate")
    require(native_dispatch or any(item["number"] == pr["number"] and item["head"]["sha"] == head
                and item["head"]["repo"]["id"] == repo_id for item in run["pull_requests"]),
            "run is not associated with candidate PR")
    artifact = client.get(prefix + "/actions/artifacts/" + str(aid))
    expected_name = record["producer"] + "-" + head + ("-run-" + str(run_id) if schema in {"root-coverage-transport-v3","root-coverage-transport-v4","root-coverage-transport-v5","root-coverage-transport-v5-draft","root-coverage-transport-v6","root-coverage-transport-v6-draft"} else "") + "-attempt-" + str(record["run_attempt"])
    require(artifact["id"] == aid and artifact["name"] == expected_name
            and artifact["expired"] is False and type(artifact["size_in_bytes"]) is int and artifact["size_in_bytes"] > 0,
            "wrong/expired producer artifact")
    require(artifact["digest"] == "sha256:" + digest(record["archive_sha256"]), "archive digest differs")
    workflow = artifact["workflow_run"]
    require(workflow["id"] == run_id and workflow["repository_id"] == repo_id
            and workflow["head_repository_id"] == repo_id and workflow["head_sha"] == head,
            "artifact does not belong to producer candidate/run")
    if measurement:
        from attempt_binding import verify_mac_measurement_attempt
        verify_mac_measurement_attempt(client,prefix,head,record,artifact)
    return artifact


def verify_transport(client, comment_id, expected_head, local_pins):
    """Legacy diagnostic only; the v5 transport entry never calls this."""
    return _verify_transport(client, comment_id, expected_head, local_pins, "root-coverage-transport-v2")


def verify_reviewed_transport(client, comment_id, expected_head, local_pins, *, schema="root-coverage-transport-v3"):
    from attempt_binding import verify_attempt
    require(schema in {"root-coverage-transport-v3","root-coverage-transport-v4","root-coverage-transport-v5","root-coverage-transport-v5-draft","root-coverage-transport-v6","root-coverage-transport-v6-draft"},"unknown reviewed transport version")
    binding = _verify_transport(client, comment_id, expected_head, local_pins, schema)
    prefix = "/repos/" + REPOSITORY
    comment = client.get(prefix + "/issues/comments/" + str(comment_id))
    require(hashlib.sha256(comment['body'].encode()).hexdigest() == binding['comment_body_sha256'], 'Root handoff changed')
    payload = json.loads(comment['body'][len(PIN_MARKER):])
    fields = {'producer','repository','run_id','run_attempt','job_id','artifact_id','archive_sha256',
              'bundle_manifest_sha256','upload_step_number'}
    contexts=[]
    for record in payload['producers']:
        require(set(record) == fields and record['repository'] == REPOSITORY, 'incomplete producer attempt binding')
        artifact = verify_producer(client,prefix,repo_id_for(client,prefix),
            client.get(prefix+'/pulls/'+str(binding['pr'])),expected_head,record,schema,bootstrap=binding.get("bootstrap"))
        from attempt_binding import verify_mac_measurement_attempt
        verifier=verify_mac_measurement_attempt if record['producer']=='mac-workspace-all-features' and schema in {'root-coverage-transport-v6','root-coverage-transport-v6-draft'} else verify_attempt
        context = verifier(client,prefix,expected_head,record,artifact)
        context['source_snapshot_sha256'] = local_pins['source_snapshot']
        contexts.append(context)
    binding.update(schema='github-primary-binding-v3', producers=contexts,
        attempt_correlations_verified=True, artifact_attempt_binding_complete=False,
        live_metadata_accepted=False)
    return binding


def repo_id_for(client,prefix):
    value=client.get(prefix)
    require(value['full_name']==REPOSITORY,'repository changed')
    return positive_id(value['id'])


def verify_complete_transport(client, comment_id, expected_head, local_pins):
    """V6 refuses the old document-less handoff; it grants no coverage admission."""
    binding=verify_reviewed_transport(client,comment_id,expected_head,local_pins,schema='root-coverage-transport-v4')
    comment=client.get('/repos/'+REPOSITORY+'/issues/comments/'+str(comment_id))
    require(hashlib.sha256(comment['body'].encode()).hexdigest()==binding['comment_body_sha256'],'Root handoff changed')
    from safe_bundle import unique_json
    from root_documents import validate_catalog
    from prefix_materialize import validate_roots
    payload=unique_json(comment['body'][len(PIN_MARKER):].encode())
    validate_catalog(payload['documents'],local_pins)
    validate_roots(payload['canonical_roots'])
    binding.update(schema='github-primary-binding-v4',documents=payload['documents'],canonical_roots=payload['canonical_roots'])
    return binding


def verify_v7_complete_transport(client,comment_id,head,pins):
    binding=verify_reviewed_transport(client,comment_id,head,pins,schema='root-coverage-transport-v5')
    comment=client.get('/repos/'+REPOSITORY+'/issues/comments/'+str(comment_id))
    require(hashlib.sha256(comment['body'].encode()).hexdigest()==binding['comment_body_sha256'],'Root final handoff changed')
    from safe_bundle import unique_json
    from root_documents import validate_catalog
    from prefix_materialize import validate_roots
    payload=unique_json(comment['body'][len(PIN_MARKER):].encode())
    validate_catalog(payload['documents'],pins);validate_roots(payload['canonical_roots'])
    binding.update(schema='github-primary-binding-v5',documents=payload['documents'],canonical_roots=payload['canonical_roots'])
    return binding
