"""UNIT actual V7 entry rejects absent or substituted source/code/Git authorities."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from common import InvalidEvidence,artifact,source_modes
from unit_v7_fixture import V7Fixture,CODE_ROOT,object_oid
from unit_transport_fixture import PREFIX
from github_binding import PIN_MARKER
from native_bootstrap import verify_bootstrap,stage_bootstrap,install_bootstrap,MARKER
from v7_binding import verify_v7_complete_transport
from transport_v6 import fetch_complete
from transport_v7 import prepare_ready
from execution_authority import GitAuthority,CodeAuthority


class V7NativeWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve();self.f=V7Fixture(self.root)

    def test_actual_native_job_entry_passes_external_four_arguments_then_packages_receipt(self):
        from native_job import run_job
        from unit_v7_fixture import generate_unit_native_run
        f=self.f;runner=self.root/'runner-temp';runner.mkdir();events=[]
        from unit_v7_fixture import UnitArchiveHTTP
        import subprocess
        http=UnitArchiveHTTP(f);f.client.token='UNIT readonly credential'
        def command(argv,**kwargs):
            if argv[0]=='/usr/bin/git':return f.git.run(argv,**kwargs)
            events.append(argv)
            if argv[0]=='docker':
                from unit_native_roles import unit_docker_image
                return unit_docker_image(argv,**kwargs)
            if argv[0]!='docker':generate_unit_native_run(f,argv,kwargs['cwd'])
            return subprocess.CompletedProcess(argv,0)
        environment={'GITHUB_ACTIONS':'true','GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_REPOSITORY':'yukiyukiyukihiro/katana-chat-ui',
            'GITHUB_JOB':'native','GITHUB_SHA':f.head,'GITHUB_RUN_ID':'11','GITHUB_RUN_ATTEMPT':'1'}
        with patch.dict('os.environ',environment),patch('urllib.request.build_opener',return_value=http), \
             patch('subprocess.run',side_effect=command):
            result=run_job(f.client,f.head,18,f.f.workspace,runner)
        self.assertEqual(len(events),5);self.assertEqual(events[0][:2],['docker','pull'])
        self.assertEqual(events[2][:2],['docker','build']);self.assertNotIn('--tag',events[2])
        for flag in ('--source-snapshot','--source-snapshot-sha256','--reviewed-anchor','--reviewed-anchor-sha256','--io-bindings','--io-bindings-sha256','--canonical-cargo','--image-id','--image-receipt','--image-receipt-sha256','--cohort-id'):
            self.assertIn(flag,events[-1])
        self.assertFalse(result['formal_admission'])
        bundle=json.loads((f.f.workspace/'tmp/coverage-required/bundles/native-11-1/bundle.json').read_text())
        self.assertTrue(any(record['canonical'].endswith('/bootstrap-receipt.json') for record in bundle['files']))

    def test_native_job_rejects_wrong_event_head_or_ordinary_shell_before_execution(self):
        from native_job import run_job
        f=self.f;runner=self.root/'runner-temp';runner.mkdir()
        with patch.dict('os.environ',{'GITHUB_ACTIONS':'false'}),patch('native_job.execute') as execute,self.assertRaises(InvalidEvidence):
            run_job(f.client,f.head,18,f.f.workspace,runner)
        execute.assert_not_called()

    def test_pre_native_root_publication_works_without_final_native_success(self):
        from publish_native_bootstrap import publish
        from root_documents import blob_oid
        import base64
        f=self.f;native=f.client.payload()['producers'][1]
        f.client.data.pop(PREFIX+'/issues/comments/8');f.client.data.pop(PREFIX+'/actions/runs/'+str(native['run_id']))
        f.client.authenticated_user=lambda:f.client.data[PREFIX]['owner']
        def post(endpoint,value):
            if endpoint.endswith('/git/blobs'):
                raw=base64.b64decode(value['content']);oid=blob_oid(raw)
                f.client.data[PREFIX+'/git/blobs/'+oid]={'sha':oid,'size':len(raw),'encoding':'base64','content':value['content']};return {'sha':oid}
            comment=deepcopy(f.client.data[PREFIX+'/issues/comments/18']);comment.update(id=28,body=value['body'])
            f.client.data[PREFIX+'/issues/comments/28']=comment;return {'id':28}
        f.client.post=post
        index={name:f.index[name] for name in ('anchor','source_snapshot','anchor_review')}
        with patch.dict('os.environ',{'GITHUB_ACTIONS':'false'}):result=publish(f.client,f.bootstrap_payload,index,self.root)
        self.assertEqual(result['comment_id'],28);self.assertFalse(result['formal_admission'])

    def test_final_six_document_publisher_connects_v5_draft_native_receipt_to_v5_transport(self):
        from publish_root_documents import publish
        from root_documents import blob_oid
        import base64
        f=self.f;payload=f.client.payload();payload['schema']='root-coverage-transport-v5-draft'
        payload.pop('documents');payload.pop('canonical_roots');f.client.set_payload(payload)
        f.client.authenticated_user=lambda:f.client.data[PREFIX]['owner']
        def post(endpoint,value):
            if endpoint.endswith('/git/blobs'):
                raw=base64.b64decode(value['content']);oid=blob_oid(raw)
                f.client.data[PREFIX+'/git/blobs/'+oid]={'sha':oid,'size':len(raw),'encoding':'base64','content':value['content']};return {'sha':oid}
            comment=deepcopy(f.client.data[PREFIX+'/issues/comments/8']);comment.update(id=29,body=value['body'])
            f.client.data[PREFIX+'/issues/comments/29']=comment;return {'id':29}
        f.client.post=post;roots=sorted([str(f.f.origin),str(f.f.workspace)])
        with patch.dict('os.environ',{'GITHUB_ACTIONS':'false'}):result=publish(f.client,8,f.head,f.index,roots,self.root)
        self.assertEqual(result['comment_id'],29);self.assertFalse(result['formal_admission'])
        verified=verify_v7_complete_transport(f.client,29,f.head,f.pins)
        self.assertEqual(verified['bootstrap']['comment_id'],18)
        self.assertEqual(verified['documents'],f.catalog)

    def test_git_authority_cannot_dereference_a_symlink_git_directory(self):
        f=self.f;other=self.root/'authority-alias';other.mkdir();(other/'.git').symlink_to(f.f.workspace/'.git',target_is_directory=True)
        with self.assertRaises(InvalidEvidence):GitAuthority(other,f.head)

    def test_candidate_workflow_and_final_cli_have_concrete_native_and_collect_argv(self):
        candidate=(CODE_ROOT/'scripts/coverage/fixtures/legacy/coverage-matrix-candidate.yml').read_text()
        transport=(CODE_ROOT/'scripts/coverage/fixtures/legacy/coverage-matrix-transport.yml').read_text()
        self.assertIn('scripts/coverage/native_job.py',candidate);self.assertIn('--bootstrap-comment-id',candidate)
        self.assertIn('Publish coverage producer bundle',candidate)
        self.assertNotIn('Fail closed before an unbound native run',candidate)
        self.assertIn('scripts/coverage/transport_v8.py',transport);self.assertIn('--collect',transport)
        self.assertIn('--candidate-checkout',transport)
        import ast
        tree=ast.parse((CODE_ROOT/'scripts/coverage/transport_v7.py').read_text())
        options=[node.args[0].value for node in ast.walk(tree) if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute)
            and node.func.attr=='add_argument' and node.args and isinstance(node.args[0],ast.Constant)]
        self.assertIn('--collect',options);self.assertIn('--candidate-checkout',options)
