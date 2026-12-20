"""UNIT outer consumer over actual safe ZIP/restore and official fixture JSON."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from common import sha256,artifact
from artifacts import InvalidEvidence
from safe_bundle import restore_bundle
from chain_consume import wait_for_ci,verify_result,choose_run,release_relationship
from unit_virtual_git import virtual_code_git
from unit_v7_fixture import CODE_ROOT
import test_common_aggregate as fixture_module
from unit_common_chain import PrimaryFixture
from chain_context import PREFIX


class ResultConsumerTests(fixture_module.AggregateChainTests):
    # Inherit only fixture setup; separate suite does not count inherited aggregate tests twice.
    test_actual_mapped_aggregate_keeps_source_rawJSON_bytes_and_all_raw_and_1000=None
    test_mixed_attempt_or_head_packet_is_rejected_before_any_collect=None
    test_canonical_file_conflict_after_rehash_is_rejected_without_code_import=None

    def restore(self):
        packaged,status,summary=self.run_aggregate();self.assertEqual(status,0)
        source=self.e.f.workspace;archive=source/'tmp/UNIT-final.zip';archive.parent.mkdir(exist_ok=True)
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_STORED) as zipped:
            root=Path(packaged['bundle_directory'])
            for path in root.rglob('*'):
                if path.is_file():zipped.write(path,str(path.relative_to(root)))
        context=json.loads((root/'bundle.json').read_text())['context']
        restored=restore_bundle(archive,sha256(archive),packaged['manifest_sha256'],context,source/'tmp/UNIT-restored',source)
        return restored,summary

    def verify(self,restored):
        with patch.dict(os.environ,{'GITHUB_ACTIONS':'true','GITHUB_WORKFLOW_SHA':self.e.git.head}),virtual_code_git(self.e):
            return verify_result(restored,self.e.context,self.e.f.workspace,CODE_ROOT,self.e.f.workspace/'tmp/UNIT-consumer')

    def test_actual_consumer_reuses_same_official_JSON_and_Git_source_without_running_LLVM(self):
        restored,summary=self.restore();before=len(self.e.f.invocations)
        actual,result=self.verify(restored);self.assertEqual(actual,summary);self.assertTrue(result['admission'])
        self.assertEqual(len(self.e.f.invocations),before,'consumer must not run a new toolchain/build')
        self.assertEqual(result['uncovered'],0)

    def test_changed_officialJSON_or_relabelled_context_is_rejected(self):
        restored,summary=self.restore();row=restored['files'][summary['result']['path']]
        path=Path(row['physical']);value=json.loads(path.read_text());value['cohort_context']=dict(value['cohort_context'],run_attempt=999)
        path.write_text(json.dumps(value));row.update(sha256=sha256(path),size=path.stat().st_size)
        with self.assertRaises(InvalidEvidence):self.verify(restored)

    def test_dirty_or_different_actual_source_is_not_a_final_CI_consumer(self):
        restored,_=self.restore();self.e.git.dirty=True
        with self.assertRaisesRegex(InvalidEvidence,'dirty'):self.verify(restored)


class OuterRunTests(unittest.TestCase):
    def setUp(self):
        self.f=PrimaryFixture();run=self.f.data[PREFIX+'/actions/runs/456']
        run.update(run_number=9,status='completed',conclusion='success',head_branch='master',event='push')
        run['path']='.github/workflows/ci.yml';self.run=run
        self.f.workflow_runs=lambda head,event,page:{'total_count':1,'workflow_runs':[deepcopy(self.run)]}

    def test_wait_uses_latest_run_and_refuses_failed_attempt(self):
        running=dict(self.run,id=999,run_number=10,run_attempt=2,status='in_progress',conclusion=None)
        self.f.workflow_runs=lambda head,event,page:{'workflow_runs':[self.run,running]}
        with patch('chain_consume.time.sleep',side_effect=lambda _:running.update(status='completed',conclusion='success')) as pause:
            self.assertEqual(wait_for_ci(self.f,'b'*40,'release'),(999,2))
            pause.assert_called_once()
        running.update(conclusion='failure')
        with self.assertRaises(InvalidEvidence):
            wait_for_ci(self.f,'b'*40,'release')

    def test_absent_ci_times_out_without_selecting_unrelated_run(self):
        self.run.update(head_sha='c'*40)
        with patch('chain_consume.time.monotonic',side_effect=[0,6000]),self.assertRaisesRegex(InvalidEvidence,'timed out'):
            wait_for_ci(self.f,'b'*40,'release')

    def test_release_requires_whole_completed_success_CI_not_current_workflow(self):
        result,repo=choose_run(self.f,'b'*40,'release');self.assertEqual(result,self.run)
        for status,conclusion in [('in_progress',None),('completed','failure'),('completed','cancelled'),('completed','skipped')]:
            self.run.update(status=status,conclusion=conclusion)
            with self.subTest(status=status,conclusion=conclusion),self.assertRaises(InvalidEvidence):choose_run(self.f,'b'*40,'release')
        self.run.update(status='completed',conclusion='success',path='.github/workflows/release.yml')
        with self.assertRaises(InvalidEvidence):choose_run(self.f,'b'*40,'release')

    def test_wrong_repository_source_or_latest_failed_attempt_cannot_fallback_to_old_success(self):
        for mutate in (lambda:self.run.update(head_sha='c'*40),lambda:self.run['repository'].update(id=999)):
            old=deepcopy(self.run);mutate()
            with self.assertRaises(InvalidEvidence):choose_run(self.f,'b'*40,'release')
            self.run.clear();self.run.update(old)
        # The current primary run attempt wins; no alternate successful artifact/run fallback.
        self.run.update(run_attempt=3,conclusion='failure')
        with self.assertRaises(InvalidEvidence):choose_run(self.f,'b'*40,'release')
