"""UNIT only: actual v8 entry, fixture Git/LLVM/GitHub; no live acceptance."""
from copy import deepcopy
from functools import wraps
import json
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch
from common import InvalidEvidence,artifact
from unit_v8_fixture import V8Fixture,CODE_ROOT
from unit_transport_fixture import PREFIX
from transport_v6 import fetch_complete
from transport_v8 import prepare_ready
from v8_binding import verify_v8_complete_transport
from mac_measurement import facts
from native_bootstrap import stage_bootstrap,install_bootstrap
from execution_authority import GitAuthority


class V8PublisherTests(unittest.TestCase):
    def test_existing_root_publishes_bootstrap_v2_then_six_document_v6_with_fixture_posts_only(self):
        import base64
        from publish_root_documents import publish
        from publish_native_bootstrap import publish as publish_native
        from root_documents import blob_oid
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve();f=V8Fixture(root);posts=[]
            f.client.authenticated_user=lambda:f.client.data[PREFIX]['owner']
            def post(endpoint,value):
                posts.append(endpoint)
                if endpoint.endswith('/git/blobs'):
                    raw=base64.b64decode(value['content'],validate=True);oid=blob_oid(raw)
                    f.client.data[PREFIX+'/git/blobs/'+oid]={'sha':oid,'size':len(raw),'encoding':'base64','content':value['content']}
                    return {'sha':oid}
                self.assertEqual(endpoint,PREFIX+'/issues/7/comments')
                number=19 if len([p for p in posts if p.endswith('/comments')])==1 else 20
                comment=deepcopy(f.client.data[PREFIX+'/issues/comments/8']);comment.update(id=number,body=value['body'])
                f.client.data[PREFIX+'/issues/comments/'+str(number)]=comment
                return {'id':number}
            f.client.post=post
            with patch.dict('os.environ',{'GITHUB_ACTIONS':'false'}):
                bootstrap=publish_native(f.client,f.bootstrap_payload,{name:f.index[name] for name in ('anchor','source_snapshot','anchor_review')},root)
                self.assertEqual(bootstrap['schema'],'github-native-bootstrap-v2')
                payload=f.client.payload();payload['schema']='root-coverage-transport-v6-draft'
                payload.pop('documents');payload.pop('canonical_roots');f.client.set_payload(payload)
                result=publish(f.client,8,f.head,f.index,[str(f.f.origin),str(f.f.workspace)],root)
            self.assertFalse(result['formal_admission']);self.assertEqual(result['four_external_pins'],f.pins)
            self.assertEqual(len([p for p in posts if p.endswith('/git/blobs')]),9)
            from github_binding import PIN_MARKER
            self.assertEqual(json.loads(f.client.data[PREFIX+'/issues/comments/20']['body'][len(PIN_MARKER):])['schema'],'root-coverage-transport-v6')
