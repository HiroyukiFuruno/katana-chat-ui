"""UNIT-only Git blob -> flat staging -> prefix tree -> unchanged validators."""
import base64
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from common import InvalidEvidence,sha256
from unit_prefix_fixture import PrefixFixture
from unit_transport_fixture import PREFIX,HEAD
from root_documents import read_blob,validate_catalog
from prefix_materialize import assigned,verify_materialized
from transport_v6 import fetch_complete,materialize_complete
from io_paths import load_io,operation
from artifacts import check_artifact,check_sources
from reviewed_anchor import load_anchor
from source_scope import workspace_sources
from required_policy import required_scope


class PrefixTransportTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory();self.addCleanup(self.temporary.cleanup)
        self.root=Path(self.temporary.name);self.fixture=PrefixFixture(self.root)

    def fetch(self):
        f=self.fixture
        with patch('transport_v6.download_archive',side_effect=f.download):fetch_complete(f.client,8,HEAD,f.staging,self.root)

    def prepare(self):
        f=self.fixture;return materialize_complete(f.client,8,HEAD,f.staging,f.output,self.root)

    def test_all_source_bytes_seven_members_locks_and_canonical_json_survive(self):
        f=self.fixture;self.fetch();result=self.prepare();io=load_io(result['bindings_path'],result['bindings_sha256'])
        self.assertFalse(result['formal_admission']);self.assertFalse(result['live_accepted'])
        self.assertNotEqual(io.physical(f.f.workspace),f.f.workspace)
        anchor=load_anchor(f.f.anchor_record,f.f.anchor_record['sha256'],io=io)
        snapshot=check_sources(f.f.plan,anchor['expected']['source_count'],io=io)
        scope=workspace_sources(f.f.plan,snapshot,anchor['workspace_manifests'],io=io);required_scope(f.f.plan,snapshot,scope)
        from common import LOCKS,MEMBERS
        self.assertEqual({n for n in snapshot if n.endswith('Cargo.lock')},LOCKS);self.assertEqual(len(scope['members']),len(MEMBERS))
        for canonical,raw,mode in f.producer_files:self.assertEqual(io.physical(canonical).read_bytes(),raw)
        with operation(io),self.assertRaisesRegex(InvalidEvidence,'omitted explicit'):check_artifact(f.f.anchor_record)

    def test_old_documentless_handoff_is_rejected(self):
        f=self.fixture;payload=f.client.payload();payload['schema']='root-coverage-transport-v3';payload.pop('documents');payload.pop('canonical_roots');f.client.set_payload(payload)
        with self.assertRaises(InvalidEvidence):f.binding()
        self.assertFalse(f.output.exists())

    def test_each_external_pin_and_each_document_role_is_required(self):
        f=self.fixture
        for name in f.pins:
            with self.subTest(pin=name),self.assertRaises(InvalidEvidence):validate_catalog(f.catalog,dict(f.pins,**{name:'0'*64}))
        for name in f.catalog:
            records=deepcopy(f.catalog);records.pop(name)
            with self.subTest(role=name),self.assertRaises(InvalidEvidence):validate_catalog(records,f.pins)

    def test_primary_blob_oid_size_encoding_and_content_are_checked(self):
        f=self.fixture;record=f.catalog['plan'];endpoint=PREFIX+'/git/blobs/'+record['blob_oid'];original=deepcopy(f.client.data[endpoint])
        for key,value in [('sha','0'*40),('size',True),('size',record['size']+1),('encoding','utf-8'),('content','!'),('content',base64.b64encode(b'UNIT wrong').decode())]:
            f.client.data[endpoint]=dict(original,**{key:value})
            with self.subTest(key=key),self.assertRaises((InvalidEvidence,ValueError)):read_blob(f.client,record)
        f.client.data[endpoint]=original

    def test_missing_review_blob_cannot_save_success_binding(self):
        f=self.fixture;f.client.data.pop(PREFIX+'/git/blobs/'+f.catalog['plan_review']['blob_oid'])
        with self.assertRaises(KeyError):self.fetch()
        self.assertFalse((f.staging/'binding.json').exists())

    def test_omitted_extra_nested_alias_parent_and_collision_prefixes_fail(self):
        for roots in [['/UNIT/other'],['/UNIT/root','/UNIT/unused'],['/UNIT/root','/UNIT/root/nested'],['/UNIT/root','/unit/root'],['/UNIT/root','/unit/root/nested'],['/UNIT/../root'],['/']]:
            with self.subTest(roots=roots),self.assertRaises(InvalidEvidence):assigned({'/UNIT/root/a':{}},roots)
        with self.assertRaises(InvalidEvidence):assigned({'/UNIT/root/a':{},'/UNIT/root/a/b':{}},['/UNIT/root'])

    def test_executable_mode_is_preserved(self):
        from prefix_materialize import materialize
        f=self.fixture;source=self.root/'flat';source.mkdir();tool=source/'tool';tool.write_bytes(b'UNIT tool');tool.chmod(0o755)
        files={'/UNIT/root/tools/tool':{'physical':str(tool),'sha256':sha256(tool),'size':tool.stat().st_size,'mode':'100755'}}
        binding={'staging_root':str(source),'canonical_roots':['/UNIT/root'],'candidate_head':HEAD,'comment_body_sha256':'b'*64,'external_pins':f.pins}
        result=materialize({'UNIT':{'files':files}},binding,f.output,self.root);io=load_io(result['bindings_path'],result['bindings_sha256'])
        self.assertTrue(io.physical('/UNIT/root/tools/tool').stat().st_mode&0o100)
        self.assertEqual(io.physical('/UNIT/root/tools/tool').read_bytes(),b'UNIT tool')

    def test_mutable_staging_index_cannot_repin_document_mode(self):
        f=self.fixture;self.fetch();path=f.staging/'restored.json';data=json.loads(path.read_text());data['root-documents']['files'][f.catalog['plan']['path']]['mode']='100755';path.write_text(json.dumps(data))
        with self.assertRaises(InvalidEvidence):self.prepare()
        self.assertFalse((f.output/'transport-ready.json').exists())

    def test_extra_file_and_directory_in_materialized_tree_are_rejected(self):
        f=self.fixture;self.fetch();result=self.prepare();mapping=json.loads(Path(result['bindings_path']).read_text());root=Path(next(iter(mapping['bindings'].values())))
        (root/'extra').write_bytes(b'UNIT extra')
        with self.assertRaises(InvalidEvidence):verify_materialized(result['files'],mapping['canonical_roots'],mapping['bindings'])
        (root/'extra-directory').mkdir()
        with self.assertRaises(InvalidEvidence):verify_materialized(result['files'],mapping['canonical_roots'],mapping['bindings'])

    def test_root_comment_changed_after_copy_refuses_ready_receipt(self):
        f=self.fixture;self.fetch()
        from prefix_materialize import materialize
        def changed(*args,**kwargs):
            result=materialize(*args,**kwargs);f.client.data[PREFIX+'/issues/comments/8']['body']+=' ';return result
        with patch('transport_v6.materialize',side_effect=changed),self.assertRaises(InvalidEvidence):self.prepare()
        self.assertFalse((f.output/'transport-ready.json').exists())

    def test_root_comment_change_during_final_pinned_review_cannot_publish_ready(self):
        f=self.fixture;self.fetch()
        from review_pins import PinnedReview
        original=PinnedReview.verify
        def changed(instance):
            result=original(instance)
            f.client.data[PREFIX+'/issues/comments/8']['body']+=' '
            return result
        with patch.object(PinnedReview,'verify',changed),self.assertRaises(InvalidEvidence):self.prepare()
        self.assertFalse((f.output/'transport-ready.json').exists())

    def test_output_ancestor_symlink_does_not_write_outside(self):
        f=self.fixture;self.fetch();outside=self.root/'outside';outside.mkdir();(self.root/'tmp/coverage-required/materialized').symlink_to(outside,target_is_directory=True)
        with self.assertRaises(InvalidEvidence):self.prepare()
        self.assertEqual(list(outside.iterdir()),[])


class RootPublicationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.f=PrefixFixture(self.root);self.posts=[]
        payload=self.f.client.payload();payload['schema']='root-coverage-transport-v3';payload.pop('documents');payload.pop('canonical_roots');self.f.client.set_payload(payload)
        self.f.client.authenticated_user=lambda:self.f.client.data[PREFIX]['owner']
        self.f.client.post=self.post

    def post(self,endpoint,value):
        self.posts.append((endpoint,deepcopy(value)))
        if endpoint.endswith('/git/blobs'):
            raw=base64.b64decode(value['content'],validate=True)
            from root_documents import blob_oid
            oid=blob_oid(raw);self.f.client.data[PREFIX+'/git/blobs/'+oid]={'sha':oid,'encoding':'base64','size':len(raw),'content':value['content']}
            return {'sha':oid}
        self.assertEqual(endpoint,PREFIX+'/issues/7/comments')
        comment=deepcopy(self.f.client.data[PREFIX+'/issues/comments/8']);comment.update(id=9,body=value['body'])
        self.f.client.data[PREFIX+'/issues/comments/9']=comment
        return {'id':9}

    def publish(self):
        from publish_root_documents import publish
        return publish(self.f.client,8,HEAD,self.f.index,[str(self.f.f.origin)],self.root)

    def test_existing_root_publisher_transports_same_six_blobs_and_four_pins_without_approval_flag(self):
        with patch.dict('os.environ',{'GITHUB_ACTIONS':'false'}):result=self.publish()
        self.assertFalse(result['formal_admission']);self.assertEqual(result['four_external_pins'],self.f.pins)
        self.assertEqual(len([e for e,v in self.posts if e.endswith('/git/blobs')]),6)
        from github_binding import verify_complete_transport
        binding=verify_complete_transport(self.f.client,9,HEAD,self.f.pins)
        self.assertFalse(binding['artifact_attempt_binding_complete'])
        self.assertEqual(binding['documents'],self.f.catalog)
        self.assertNotIn('approved',self.f.client.data[PREFIX+'/issues/comments/9']['body'])

    def test_actions_identity_and_wrong_publisher_cannot_post_root_pins(self):
        with patch.dict('os.environ',{'GITHUB_ACTIONS':'true'}),self.assertRaises(InvalidEvidence):self.publish()
        self.assertEqual(self.posts,[])
        self.f.client.authenticated_user=lambda:{'id':99999}
        with patch.dict('os.environ',{'GITHUB_ACTIONS':'false'}),self.assertRaises(InvalidEvidence):self.publish()
        self.assertEqual(self.posts,[])

    def test_source_handoff_changed_during_blob_publication_cannot_publish_new_comment(self):
        original=self.post
        def changed(endpoint,value):
            result=original(endpoint,value)
            self.f.client.data[PREFIX+'/issues/comments/8']['body']+=' '
            return result
        self.f.client.post=changed
        with patch.dict('os.environ',{'GITHUB_ACTIONS':'false'}),self.assertRaises(InvalidEvidence):self.publish()
        self.assertFalse(any(e.endswith('/comments') for e,v in self.posts))
