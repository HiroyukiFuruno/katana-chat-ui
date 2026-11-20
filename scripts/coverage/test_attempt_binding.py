"""UNIT metadata negatives; API/job fields are fixtures, not live acceptance."""
from copy import deepcopy
import unittest
from common import InvalidEvidence
from github_binding import verify_reviewed_transport
from unit_transport_fixture import StrictUnitGitHub,PREFIX,HEAD,PINS
from test_github_binding import UnitGitHub


class AttemptBindingTests(unittest.TestCase):
    def verify(self,client):return verify_reviewed_transport(client,8,HEAD,PINS)

    def test_primary_attempt_job_step_artifact_context_corresponds(self):
        result=self.verify(StrictUnitGitHub())
        self.assertTrue(result['attempt_correlations_verified'])
        self.assertFalse(result['formal_admission'])
        self.assertFalse(result['artifact_attempt_binding_complete'])
        self.assertFalse(result['live_metadata_accepted'])
        self.assertEqual({p['run_attempt'] for p in result['producers']},{1})

    def test_legacy_diagnostic_never_qualifies_for_new_restore_entry(self):
        with self.assertRaises(InvalidEvidence):self.verify(UnitGitHub())

    def test_same_run_head_old_attempt_or_other_job_upload_is_rejected(self):
        for field,value in [('id',999),('run_id',41),('head_sha','b'*40),('name','other'),
                            ('conclusion','failure')]:
            client=StrictUnitGitHub();client.attempt_jobs[40][field]=value
            with self.subTest(field=field),self.assertRaises(InvalidEvidence):self.verify(client)
        client=StrictUnitGitHub();payload=client.payload();payload['producers'][0]['run_attempt']=2
        client.set_payload(payload);client.data[PREFIX+'/actions/runs/40']['run_attempt']=2
        artifact=client.data[PREFIX+'/actions/artifacts/50'];artifact['name']=artifact['name'][:-1]+'2'
        with self.assertRaises(InvalidEvidence):self.verify(client)

    def test_outside_upload_interval_and_changed_step_rejected(self):
        for field,value in [('created_at','2026-11-19T00:00:10Z'),('updated_at','2026-11-20T00:00:21Z'),
                            ('created_at','2026-11-20T00:00:10'),('updated_at','invalid')]:
            client=StrictUnitGitHub();client.data[PREFIX+'/actions/artifacts/50'][field]=value
            with self.subTest(field=field,value=value),self.assertRaises((InvalidEvidence,ValueError)):self.verify(client)
        for field,value in [('name','other'),('number',3),('conclusion','failure')]:
            client=StrictUnitGitHub();client.attempt_jobs[40]['steps'][0][field]=value
            with self.subTest(field=field),self.assertRaises(InvalidEvidence):self.verify(client)

    def test_missing_duplicate_and_inconsistent_attempt_job_pages_rejected(self):
        client=StrictUnitGitHub();job=deepcopy(client.attempt_jobs[40])
        for response in ({'total_count':1,'jobs':[]},{'total_count':2,'jobs':[job,job]},
                         {'total_count':True,'jobs':[job]}):
            client.jobs_page=lambda endpoint,page:deepcopy(response)
            with self.subTest(response=response),self.assertRaises(InvalidEvidence):self.verify(client)

    def test_missing_manifest_sha_wrong_repository_and_bool_attempt_rejected(self):
        for change in ({'bundle_manifest_sha256':'0'},{'repository':'other/repo'},{'run_attempt':True}):
            client=StrictUnitGitHub();payload=client.payload();payload['producers'][0].update(change);client.set_payload(payload)
            with self.subTest(change=change),self.assertRaises(InvalidEvidence):self.verify(client)

    def test_strict_path_rejects_wrong_repo_head_run_artifact_and_digest(self):
        changes=[(PREFIX,('full_name',),'other/repo'),(PREFIX+'/pulls/7',('head','sha'),'b'*40),
            (PREFIX+'/actions/runs/40',('id',),41),
            (PREFIX+'/actions/artifacts/50',('workflow_run','id'),41),
            (PREFIX+'/actions/artifacts/50',('workflow_run','head_sha'),'b'*40),
            (PREFIX+'/actions/artifacts/50',('digest',),'sha256:'+'0'*64)]
        for endpoint,keys,value in changes:
            client=StrictUnitGitHub();target=client.data[endpoint]
            for key in keys[:-1]:target=target[key]
            target[keys[-1]]=value
            with self.subTest(endpoint=endpoint,keys=keys),self.assertRaises(InvalidEvidence):self.verify(client)

    def test_paginated_exact_attempt_job_source_is_complete_and_stable(self):
        client=StrictUnitGitHub();base=deepcopy(client.attempt_jobs[40]);seen=[]
        original=client.jobs_page
        def pages(endpoint,page):
            if '/runs/40/' not in endpoint:return original(endpoint,page)
            seen.append((endpoint,page))
            jobs=[dict(base,id=500+i) for i in range(101)]
            return {'total_count':101,'jobs':jobs[(page-1)*100:page*100]}
        client.jobs_page=pages
        self.verify(client)
        self.assertEqual([page for endpoint,page in seen],[1,2])
        self.assertTrue(all('/runs/40/attempts/1/jobs' in endpoint for endpoint,page in seen))
        def changed(endpoint,page):
            result=pages(endpoint,page)
            if '/runs/40/' in endpoint and page==2:result['total_count']=102
            return result
        client.jobs_page=changed
        with self.assertRaisesRegex(InvalidEvidence,'pagination changed'):self.verify(client)

    def test_primary_client_uses_exact_attempt_get_url_without_redirect_fallback(self):
        import io
        from unittest.mock import patch
        from github_binding import GitHubReadClient,API
        class Response(io.BytesIO):
            status=200
            def __init__(self,url,body):super().__init__(body);self.url=url
        requests=[]
        class Opener:
            def open(self,request,**kwargs):
                requests.append(request)
                return Response(request.full_url,b'{"total_count":0,"jobs":[]}')
        client=GitHubReadClient('UNIT read credential')
        endpoint=PREFIX+'/actions/runs/40/attempts/1/jobs'
        with patch('github_binding.urllib.request.build_opener',return_value=Opener()):
            self.assertEqual(client.jobs_page(endpoint,2),{'total_count':0,'jobs':[]})
            for bad in (PREFIX+'/actions/runs/40/jobs','/repos/other/repo/actions/runs/40/attempts/1/jobs'):
                with self.assertRaises(InvalidEvidence):client.jobs_page(bad,1)
            for bad in (0,True,101):
                with self.assertRaises(InvalidEvidence):client.jobs_page(endpoint,bad)
        self.assertEqual(len(requests),1)
        self.assertEqual(requests[0].full_url,API+endpoint+'?per_page=100&page=2')
        self.assertEqual(requests[0].get_method(),'GET')

    def test_primary_client_rejects_duplicate_or_oversized_metadata(self):
        import io
        from unittest.mock import patch
        from github_binding import GitHubReadClient,API
        class Response(io.BytesIO):
            status=200
            url=API+PREFIX
        client=GitHubReadClient('UNIT')
        for body in (b'{"id":1,"id":2}',b'x'*(16*1024*1024+1)):
            class Opener:
                def open(self,request,**kwargs):return Response(body)
            with patch('github_binding.urllib.request.build_opener',return_value=Opener()),self.assertRaises(InvalidEvidence):
                client.get(PREFIX)
