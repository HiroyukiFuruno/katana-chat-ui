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


class V8EntryTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name);self.f=V8Fixture(self.root)

    def fetch(self):
        f=self.f
        with patch('transport_v6.download_archive',side_effect=f.download):
            return fetch_complete(f.client,8,f.head,f.staging,f.root,verify_binding=verify_v8_complete_transport)

    def prepare(self):
        f=self.f
        with patch('execution_authority.subprocess.run',side_effect=f.git.run):
            return prepare_ready(f.client,8,f.head,f.staging,f.output,f.root,f.f.workspace,trusted_root=CODE_ROOT)

    def test_actual_threshold_one_mac_reaches_native_and_final_entry_without_success_forgery(self):
        f=self.f;self.fetch();result,io,authority=self.prepare()
        self.assertEqual(result['complete_mac_measurement']['capture_exit'],1)
        self.assertFalse(result['complete_mac_measurement']['integer_gate']['admission'])
        self.assertEqual(f.client.data[PREFIX+'/actions/runs/40']['conclusion'],'failure')
        self.assertFalse(result['formal_admission'])
        stage=f.f.workspace/'tmp/coverage-required/native-bootstrap/v8';runner=self.root/'runner';runner.mkdir()
        with patch('native_bootstrap.download_archive',side_effect=f.download):
            binding,restored=stage_bootstrap(f.client,18,f.head,stage,f.f.workspace)
        with patch('execution_authority.subprocess.run',side_effect=f.git.run):
            ready=install_bootstrap(f.client,binding,restored,stage,f.f.workspace,runner/'fresh',runner,authority,trusted_root=CODE_ROOT)
        self.assertFalse(ready['formal_admission'])

    def test_native_complements_threshold_one_but_final_same_official_integer_json_is_required(self):
        self.fetch();f=self.f;result,io,authority=self.prepare();f.f.physical=io.physical(f.f.origin)
        from admission_execution import collect_checked
        def command(argv,*args,**kwargs):
            return f.git.run(argv,*args,**kwargs) if argv[0]=='/usr/bin/git' else f.f.unit_llvm(argv,*args,**kwargs)
        with patch('admission_execution.sys.platform','darwin'),patch('subprocess.run',side_effect=command):
            receipt,status=collect_checked(result,CODE_ROOT,authority,f.f.workspace/'tmp/coverage-required/collector/v8',io=io)
        self.assertEqual((status,receipt['count'],receipt['covered'],receipt['uncovered']),(0,1,1,0))
        self.assertFalse(receipt['formal_admission'])

    def test_measurement_rejects_missing_command_test_failure_export_failure_or_non_one_exit(self):
        f=self.f.f;capture=json.loads(Path(f.anchor['baseline']['capture']['path']).read_text())
        original=json.loads(Path(capture['run']['path']).read_text());invocation=capture['invocation']
        for name,status in [('trace0',1),('trace1',1),('json',1),('metadata',1),('mac-gate',2)]:
            with self.subTest(command=name):
                changed=deepcopy(original);changed['commands'][name]['exit']=status
                model=deepcopy(f.anchor);body=dict(capture,run=f.file('bad-run.json',changed))
                model['baseline']['capture']=f.file('bad-capture.json',body)
                with self.assertRaises(InvalidEvidence):facts(model,invocation)
        changed=deepcopy(original);changed['commands'].pop('trace1')
        model=deepcopy(f.anchor);model['baseline']['capture']=f.file('bad-capture.json',dict(capture,run=f.file('bad-run.json',changed)))
        with self.assertRaises(InvalidEvidence):facts(model,invocation)

    def test_measurement_rejects_diagnostics_wrong_flags_source_or_reexport(self):
        f=self.f.f;capture=json.loads(Path(f.anchor['baseline']['capture']['path']).read_text())
        run=json.loads(Path(capture['run']['path']).read_text())
        for kind in ('stderr','flags','source','reexport','ignore'):
            with self.subTest(kind=kind):
                model=deepcopy(f.anchor);changed=deepcopy(run);body=deepcopy(capture)
                if kind=='stderr':changed['commands']['mac-gate']['stderr']=f.file('bad-stderr','error: failed export')
                elif kind=='flags':changed['commands']['mac-gate']['argv'][-1]='1'
                elif kind=='source':changed['source_after']=f.file('bad-after.json',{})
                elif kind=='ignore':model['ignore_filename_regex']='.*'
                else:body['reexport']=f.file('bad-reexport.json',{'exit':1,'stderr':f.file('bad-reexport.err',''),'stdout':model['baseline']['json']})
                body['run']=f.file('bad-run.json',changed);model['baseline']['capture']=f.file('bad-capture.json',body)
                with self.assertRaises(InvalidEvidence):facts(model,capture['invocation'])

    def test_workflow_local_validation_keeps_original_capture_and_exclusive_receipts(self):
        from mac_measurement import validate_directory
        f=self.f.f;parent=f.origin.parent
        capture=json.loads(Path(f.anchor['baseline']['capture']['path']).read_text())
        invocation=json.loads(Path(capture['invocation']['path']).read_text())
        (parent/'capture-invocation.json').write_text(json.dumps(invocation))
        model=deepcopy(f.anchor);model['baseline']['capture']=capture['original_capture']
        original=Path(model['baseline']['capture']['path']).read_bytes()
        (f.origin/'anchor-candidate-inputs.json').write_text(json.dumps(model))
        measurement=validate_directory(parent)
        self.assertEqual(measurement['capture_exit'],1)
        self.assertEqual(Path(model['baseline']['capture']['path']).read_bytes(),original)
        self.assertEqual(json.loads((parent/'anchor-candidate-inputs.json').read_text())['baseline']['capture']['path'],str(parent/'measured-capture.json'))
        with self.assertRaises(FileExistsError):validate_directory(parent)

    def test_other_failed_job_or_failed_validation_is_not_threshold_failure(self):
        f=self.f;old=deepcopy(f.client.attempt_jobs[40])
        for number in (1,2,3):
            f.client.attempt_jobs[40]=deepcopy(old);f.client.attempt_jobs[40]['steps'][number]['conclusion']='failure'
            with self.subTest(step=number),self.assertRaises(InvalidEvidence):self.fetch()
        f.client.attempt_jobs[40]=old
        other=deepcopy(old);other.update(id=999,name='other-required-job',conclusion='failure')
        # 別必須jobの失敗を選択jobだけの検査で見落とさないため、同attemptへ二件返す。
        original=f.client.jobs_page
        def jobs(*args,**kwargs):
            value=original(*args,**kwargs)
            if '/runs/40/' in args[0]:value={'total_count':2,'jobs':[old,other]}
            return value
        with patch.object(f.client,'jobs_page',side_effect=jobs),self.assertRaises(InvalidEvidence):self.fetch()

    def test_forged_wraps_and_both_source_and_import_aliases_are_rejected_by_actual_entry(self):
        self.fetch()
        import required_policy,semantic_ready
        original=required_policy.required_scope
        @wraps(original)
        def forged(*args,**kwargs):return original(*args,**kwargs)
        with patch.object(required_policy,'required_scope',forged),patch.object(semantic_ready,'required_scope',forged),self.assertRaisesRegex(InvalidEvidence,'wrapper (code/source|closure delegation)'):
            self.prepare()
        self.assertFalse((self.f.output/'transport-ready.json').exists())

    def test_genuine_wrapper_closure_substitution_and_cycles_are_rejected_by_actual_entry(self):
        import semantic_ready,transport_v7,transport_v8
        original=semantic_ready.semantic_ready
        for kind in ('closure','cycle'):
            with self.subTest(kind=kind):
                if kind=='cycle':
                    directory=self.root/'cycle';directory.mkdir();self.f=V8Fixture(directory)
                self.fetch()
                if kind=='closure':
                    def cell(value):return (lambda:value).__closure__[0]
                    replacement=types.FunctionType(original.__code__,original.__globals__,original.__name__,original.__defaults__,(cell(lambda:None),))
                    replacement.__dict__.update(original.__dict__);replacement.__module__=original.__module__
                else:
                    cycle=cell(None)
                    replacement=types.FunctionType(original.__code__,original.__globals__,original.__name__,original.__defaults__,(cycle,))
                    replacement.__dict__.update(original.__dict__);replacement.__wrapped__=replacement
                    cycle.cell_contents=replacement
                with patch.object(semantic_ready,'semantic_ready',replacement),patch.object(transport_v7,'semantic_ready',replacement),patch.object(transport_v8,'semantic_ready',replacement),self.assertRaises(InvalidEvidence):
                    self.prepare()
                self.assertFalse((self.f.output/'transport-ready.json').exists())

    def test_source_declared_class_method_forged_wraps_is_rejected(self):
        self.fetch()
        from io_paths import CanonicalIO
        original=CanonicalIO.physical
        @wraps(original)
        def forged(*args,**kwargs):return original(*args,**kwargs)
        with patch.object(CanonicalIO,'physical',forged),self.assertRaises(InvalidEvidence):self.prepare()
        self.assertFalse((self.f.output/'transport-ready.json').exists())

    def test_collector_and_executing_import_alias_forged_wrapper_is_rejected(self):
        self.fetch()
        import collector,admission_execution
        original=collector.collect
        @wraps(original)
        def forged(*args,**kwargs):return original(*args,**kwargs)
        with patch.object(collector,'collect',forged),patch.object(admission_execution,'collect',forged),self.assertRaises(InvalidEvidence):self.prepare()
        self.assertFalse((self.f.output/'transport-ready.json').exists())

    def test_normal_io_operation_io_method_and_contextmanager_chains_are_observed(self):
        self.fetch();result,_,_=self.prepare()
        chains=result['semantic_authority']['code_authority']['wrapper_chains'].values()
        names={name for chain in chains for _,name in chain}
        for name in ('io_operation.<locals>.wrapped','io_method.<locals>.wrapped','contextmanager.<locals>.helper'):
            self.assertIn(name,names)


class V8PositiveSuccessTests(unittest.TestCase):
    def test_mac_zero_remains_valid_and_no_continue_on_error_is_added(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);f=V8Fixture(root,threshold=0)
            with patch('transport_v6.download_archive',side_effect=f.download):fetch_complete(f.client,8,f.head,f.staging,root,verify_binding=verify_v8_complete_transport)
            with patch('execution_authority.subprocess.run',side_effect=f.git.run):result,io,authority=prepare_ready(f.client,8,f.head,f.staging,f.output,root,f.f.workspace,trusted_root=CODE_ROOT)
            self.assertEqual(result['complete_mac_measurement']['capture_exit'],0)
        workflow=(CODE_ROOT/'scripts/coverage/fixtures/legacy/coverage-matrix-candidate.yml').read_text()
        self.assertIn('capture_driver.py',workflow);self.assertIn('mac_measurement.py',workflow)
        self.assertIn('--input "$GITHUB_WORKSPACE/tmp/coverage-required/mac-',workflow)
        self.assertNotIn('continue-on-error',workflow)


class V8CaptureDriverTests(unittest.TestCase):
    def test_driver_returns_actual_one_and_keeps_separate_streams_and_argv(self):
        from capture_driver import run_capture
        import subprocess
        environment={'GITHUB_ACTIONS':'true','GITHUB_EVENT_NAME':'pull_request',
            'GITHUB_REPOSITORY':'HiroyukiFuruno/katana-chat-ui','GITHUB_JOB':'mac-workspace-all-features',
            'GITHUB_RUN_ID':'40','GITHUB_RUN_ATTEMPT':'2'}
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);output=root/'tmp/coverage-required/mac-40-2'
            def child(argv,*,stdout,stderr,**kwargs):
                stdout.write(b'UNIT preserved output');return subprocess.CompletedProcess(argv,1)
            with patch.dict('os.environ',environment),patch('capture_driver.head',return_value='a'*40),patch('capture_driver.subprocess.run',side_effect=child):
                self.assertEqual(run_capture(output,root),1)
            record=json.loads((output/'capture-invocation.json').read_text())
            self.assertEqual((record['exit'],record['context']['run_attempt']),(1,2))
            self.assertEqual(Path(record['stdout']['path']).read_bytes(),b'UNIT preserved output')
            self.assertEqual(Path(record['stderr']['path']).read_bytes(),b'')
            self.assertEqual(record['argv'][-1],str(output/'measurement'))


class V8PublisherTests(unittest.TestCase):
    def test_existing_root_publishes_bootstrap_v2_then_six_document_v6_with_fixture_posts_only(self):
        import base64
        from publish_root_documents import publish
        from publish_native_bootstrap import publish as publish_native
        from root_documents import blob_oid
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);f=V8Fixture(root);posts=[]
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
