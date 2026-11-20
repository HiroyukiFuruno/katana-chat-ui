"""Final native dispatch is linked to independently published pre-native Root pins."""
import hashlib
from github_binding import verify_reviewed_transport,REPOSITORY,PIN_MARKER
from common import require,checked_json
from safe_bundle import unique_json
from root_documents import validate_catalog
from prefix_materialize import validate_roots
from artifacts import check_artifact


def verify_v7_complete_transport(client,comment_id,head,pins):
    binding=verify_reviewed_transport(client,comment_id,head,pins,schema='root-coverage-transport-v5')
    comment=client.get('/repos/'+REPOSITORY+'/issues/comments/'+str(comment_id))
    require(hashlib.sha256(comment['body'].encode()).hexdigest()==binding['comment_body_sha256'],'final V5 Root handoff changed')
    payload=unique_json(comment['body'][len(PIN_MARKER):].encode())
    validate_catalog(payload['documents'],pins);validate_roots(payload['canonical_roots'])
    binding.update(schema='github-primary-binding-v5',documents=payload['documents'],canonical_roots=payload['canonical_roots'])
    return binding


def verify_native_bootstrap_link(plan,binding,*,io):
    require(binding.get('bootstrap') is not None,'final native bootstrap authority absent')
    native=plan['producers'][1]
    manifest=checked_json(native['evidence'][0],io=io)
    links=[record for record in manifest['evidence'] if record['path'].endswith('/bootstrap-receipt.json')]
    require(len(links)==1,'native SHA-linked bootstrap receipt absent/ambiguous')
    receipt=checked_json(links[0],io=io)
    require(receipt['schema']=='coverage-native-bootstrap-ready-v1' and receipt['binding']==binding['bootstrap']
        and receipt['candidate']['candidate_head']==binding['candidate_head']
        and receipt['reviewed_anchor']==plan['anchor'] and receipt['source_snapshot']==plan['source_snapshot'],
        'native executed under a different pre-native Root authority')
    capture=checked_json(plan['baseline']['capture'],io=io)
    run=checked_json(capture['run'],io=io)
    require(run.get('canonical_cargo')==binding['bootstrap']['canonical_cargo'],'final/native canonical Cargo identity differs from fresh Mac')
    check_artifact(links[0],io=io);return links[0]
