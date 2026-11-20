"""Actual common entries with UNIT-only Git/LLVM/API, no live quality claim."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from artifacts import InvalidEvidence,artifact
from chain_context import runtime,needs_file,REQUIRED,PREFIX,completed_job
from chain_artifacts import metadata,discover,unchanged
from common_engine import prepare_plan,gate
from common import source_modes
from unit_common_chain import EngineFixture,PrimaryFixture
from unit_v7_fixture import CODE_ROOT
from directory_io import existing_directory


class PrimaryChainTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.f=PrimaryFixture();self.context=self.f.context

    def test_actual_primary_runtime_distinguishes_S_H_from_workflow_T_and_run_head(self):
        event=self.root/'event.json';event.write_text(json.dumps({'number':7,'pull_request':{'head':{'sha':'b'*40}}}))
        env={'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':self.context['repository'],'GITHUB_JOB':'native',
            'GITHUB_EVENT_NAME':'pull_request','GITHUB_EVENT_PATH':str(event),'GITHUB_WORKFLOW_SHA':'a'*40,
            'GITHUB_WORKFLOW_REF':self.context['workflow_ref'],'GITHUB_SHA':'a'*40,'GITHUB_RUN_ID':'456','GITHUB_RUN_ATTEMPT':'2'}
        with patch.dict(os.environ,env),patch('chain_context.head',side_effect=['b'*40,'a'*40]):
            self.assertEqual(runtime(self.f,self.root/'S',self.root/'T','native'),self.context)
        for field,value in [('run_attempt',1),('head_sha','c'*40),('path','.github/workflows/other.yml')]:
            old=deepcopy(self.f.data[PREFIX+'/actions/runs/456']);self.f.data[PREFIX+'/actions/runs/456'][field]=value
            with self.subTest(field=field),patch.dict(os.environ,env),patch('chain_context.head',side_effect=['b'*40,'a'*40]),self.assertRaises(InvalidEvidence):runtime(self.f,self.root/'S',self.root/'T','native')
            self.f.data[PREFIX+'/actions/runs/456']=old

    def test_empty_run_PR_array_uses_explicit_event_and_primary_PR_commit_binding(self):
        self.f.data[PREFIX+'/actions/runs/456']['pull_requests']=[]
        event=self.root/'event-empty.json';event.write_text(json.dumps({'number':7,'pull_request':{'head':{'sha':'b'*40}}}))
        env={'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':self.context['repository'],'GITHUB_JOB':'native',
            'GITHUB_EVENT_NAME':'pull_request','GITHUB_EVENT_PATH':str(event),'GITHUB_WORKFLOW_SHA':'a'*40,
            'GITHUB_WORKFLOW_REF':self.context['workflow_ref'],'GITHUB_SHA':'a'*40,'GITHUB_RUN_ID':'456','GITHUB_RUN_ATTEMPT':'2'}
        with patch.dict(os.environ,env),patch('chain_context.head',side_effect=['b'*40,'a'*40]):
            self.assertEqual(runtime(self.f,self.root/'S',self.root/'T','native'),self.context)
        self.f.data[PREFIX+'/git/commits/'+'a'*40]['parents']=[]
        with patch.dict(os.environ,env),patch('chain_context.head',side_effect=['b'*40,'a'*40]),self.assertRaises(InvalidEvidence):runtime(self.f,self.root/'S',self.root/'T','native')

    def test_every_existing_needs_failure_skip_cancel_pending_is_rejected_first(self):
        path=self.root/'needs.json';valid={key:{'result':'success','outputs':{}} for key in REQUIRED};path.write_text(json.dumps(valid));self.assertEqual(needs_file(path),valid)
        for key in REQUIRED:
            for result in ('failure','skipped','cancelled','pending'):
                bad=deepcopy(valid);bad[key]['result']=result;path.write_text(json.dumps(bad))
                with self.subTest(key=key,result=result),self.assertRaises(InvalidEvidence):needs_file(path)
        for key in REQUIRED:
            bad=deepcopy(valid);bad.pop(key);path.write_text(json.dumps(bad))
            with self.subTest(missing=key),self.assertRaises(InvalidEvidence):needs_file(path)

    def test_complete_job_inside_inprogress_run_does_not_wait_for_itself(self):
        self.f.data[PREFIX+'/actions/runs/456'].update(status='in_progress',conclusion=None)
        result=completed_job(self.f,self.context,'native',all_prerequisites=True);self.assertEqual(result['name'],'native')
        self.assertNotIn('run_attempt',result,'GitHub jobs response has no invented attempt field')

    def test_artifact_exact_attempt_name_digest_job_and_upload_interval(self):
        row=next(r for r in self.f.artifacts if r['name'].startswith('native-'))
        valid=metadata(self.f,self.context,'native',row['id'],'d'*64,'e'*64,'f'*64)
        self.assertEqual(valid['artifact'],row);self.assertEqual(discover(self.f,self.context,'native','f'*64,'e'*64),valid)
        unchanged(self.f,self.context,'native',valid)
        for field,value in [('name',row['name'].replace('attempt-2','attempt-1')),('digest','sha256:'+'0'*64),('expired',True),('created_at','2026-11-20T00:00:20Z')]:
            old=deepcopy(row);row[field]=value
            with self.subTest(field=field),self.assertRaises(InvalidEvidence):metadata(self.f,self.context,'native',row['id'],'d'*64,'e'*64,'f'*64)
            row.clear();row.update(old)
        for field,value in [('id',999),('repository_id',999),('head_repository_id',999),('head_sha','c'*40)]:
            old=deepcopy(row['workflow_run']);row['workflow_run'][field]=value
            with self.subTest(field=field),self.assertRaises(InvalidEvidence):metadata(self.f,self.context,'native',row['id'],'d'*64,'e'*64,'f'*64)
            row['workflow_run']=old

    def test_old_attempt_missing_producer_and_masked_failed_step_are_rejected(self):
        job=next(j for j in self.f.jobs if j['name']=='native')
        for change in (lambda:job.update(conclusion='failure'),lambda:job['steps'][0].update(conclusion='failure'),lambda:job.update(head_sha='c'*40)):
            old=deepcopy(job);change()
            with self.assertRaises(InvalidEvidence):completed_job(self.f,self.context,'native')
            job.clear();job.update(old)
        self.f.jobs.remove(job)
        with self.assertRaises(InvalidEvidence):completed_job(self.f,self.context,'coverage',all_prerequisites=True)

    def test_ci_never_falls_back_to_local_or_missing_token(self):
        from common_chain import main
        with patch.dict(os.environ,{'GITHUB_ACTIONS':'true'}),self.assertRaises(InvalidEvidence):main(['local','--source',str(self.root)])
        from chain_consume import consume
        with patch.dict(os.environ,{'GITHUB_ACTIONS':'false'}),self.assertRaises(InvalidEvidence):consume(self.f,self.root,CODE_ROOT,'release',self.root/'out')


class CommonEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name);self.f=EngineFixture(self.root)

    def execute(self,clean=False):
        f=self.f
        with patch('subprocess.run',side_effect=f.subprocess):
            path=f.f.origin/('plan-clean.json' if clean else 'plan-common.json')
            from io_paths import IdentityIO
            with existing_directory(path.parent) as directory:
                plan,record=prepare_plan(f.f.anchor_record,f.native_record,path,directory=directory,io=IdentityIO())
            return gate(plan,record,f.f.workspace,CODE_ROOT,f.f.origin/('result-clean' if clean else 'result-common'),require_clean=clean,tools=f.tools,io=IdentityIO())

    def test_actual_common_entry_complements_complete_below100_Mac_and_preserves_all_raw(self):
        result,status=self.execute();self.assertEqual(status,0);self.assertTrue(result['admission'])
        self.assertEqual(result['uncovered'],0);self.assertFalse(result['release_admission'])
        self.assertEqual(len(self.f.producer['objects']),4);self.assertEqual(len(self.f.producer['profiles']),6)
        self.assertTrue(self.f.f.invocations,'actual collector wrapper must consume UNIT LLVM responses')

    def test_normal_dirty_snapshot_is_quality_allowed_but_prepush_rejects_it(self):
        self.f.git.dirty=True
        result,status=self.execute();self.assertEqual(status,0);self.assertIsNone(result['source_binding']['candidate_head'])
        with self.assertRaisesRegex(InvalidEvidence,'dirty'):self.execute(True)

    def test_clean_prepush_binds_exact_all_blobs_and_modes(self):
        result,status=self.execute(True);self.assertEqual(status,0)
        self.assertEqual(result['source_binding']['candidate_head'],self.f.git.head)
        self.assertTrue(result['source_binding']['all_candidate_blobs_sha256_match']);self.assertTrue(result['source_binding']['all_modes_match'])

    def test_missing_role_and_rehashed_wrong_stage_recipe_are_rejected(self):
        f=self.f;path=f.f.origin/'native/container-build.log.result.json';row=json.loads(path.read_text());row['argv'][row['argv'].index('--network')+1]='bridge';path.write_text(json.dumps(row))
        manifest=json.loads(Path(f.native_record['path']).with_name('run-manifest.json').read_text())
        manifest['evidence']=[artifact(Path(r['path'])) for r in manifest['evidence']]
        manifest_record=f.f.file('native/run-manifest.json',manifest);f.producer['evidence']=[manifest_record];f.native_record=f.f.file('native/producer.json',f.producer)
        with self.assertRaisesRegex(InvalidEvidence,'exact native build'):self.execute()

    def test_source_lock_mode_and_loaded_code_tamper_never_reaches_official_success(self):
        path=self.f.f.workspace/'Cargo.lock';path.chmod(0o755)
        with self.assertRaises(InvalidEvidence):self.execute()

    def test_changed_final_denominator_is_rejected_before_quality_receipt(self):
        original=self.f.f.export
        def unit_uncovered(count):
            value=original(count)
            if count>1:
                for file in value['data'][0]['files']:file['summary']['lines'].update(count=2,covered=1,percent=50)
                value['data'][0]['totals']['lines'].update(count=2,covered=1,percent=50)
            return value
        # Mapping denominator change is independently rejected before any quality receipt.
        self.f.f.export=unit_uncovered
        with self.assertRaises(InvalidEvidence):self.execute()

    def test_non100_same_mapping_official_json_returns_exact_exit1(self):
        f=self.f;native=f.f.origin/'native';manifest=json.loads((native/'run-manifest.json').read_text())
        for record in f.producer['profiles']:
            path=Path(record['path']);path.write_text('UNIT_PROFILE:0');record.update(artifact(path))
        indexed=Path(f.producer['auxiliary_profiles'][0]['path']);indexed.write_text('UNIT_PROFILE:0');f.producer['auxiliary_profiles']=[artifact(indexed)]
        for row in manifest['evidence']:
            path=Path(row['path'])
            if path.name.endswith('-probe-result.json'):
                value=json.loads(path.read_text())
                def zero(v):
                    if isinstance(v,dict):
                        if 'path' in v and str(v['path']).endswith('.profraw'):
                            physical=native/'native-profiles'/Path(v['path']).name
                            v.update(sha256=artifact(physical)['sha256'],size=physical.stat().st_size)
                        for child in v.values():zero(child)
                    elif isinstance(v,list):
                        for child in v:zero(child)
                zero(value);path.write_text(json.dumps(value))
        manifest['profiles']=f.producer['profiles'];manifest['evidence']=[artifact(Path(r['path'])) for r in manifest['evidence']]
        # focus-results is a separate primary file and must match the per-case probe.
        focus=json.loads((native/'focus-probe-result.json').read_text())
        (native/'focus-results.json').write_text(json.dumps(focus['cases']))
        manifest['evidence']=[artifact(Path(r['path'])) for r in manifest['evidence']]
        f.producer['evidence']=[f.f.file('native/run-manifest.json',manifest)];f.native_record=f.f.file('native/producer.json',f.producer)
        result,status=self.execute();self.assertEqual(status,1);self.assertFalse(result['admission']);self.assertEqual(result['uncovered'],1)
