"""V8 metadata stays provisional until full Mac measurement content is checked."""
import hashlib
from common import require
from github_binding import verify_reviewed_transport,REPOSITORY,PIN_MARKER
from safe_bundle import unique_json
from root_documents import validate_catalog
from prefix_materialize import validate_roots


def verify_v8_complete_transport(client,comment_id,head,pins):
    binding=verify_reviewed_transport(client,comment_id,head,pins,schema='root-coverage-transport-v6')
    require(binding['bootstrap']['schema']=='github-native-bootstrap-v2','V8 requires the complete-measurement pre-native input')
    comment=client.get('/repos/'+REPOSITORY+'/issues/comments/'+str(comment_id))
    require(hashlib.sha256(comment['body'].encode()).hexdigest()==binding['comment_body_sha256'],'V8 Root handoff changed')
    payload=unique_json(comment['body'][len(PIN_MARKER):].encode())
    validate_catalog(payload['documents'],pins);validate_roots(payload['canonical_roots'])
    binding.update(schema='github-primary-binding-v6',documents=payload['documents'],canonical_roots=payload['canonical_roots'])
    return binding
