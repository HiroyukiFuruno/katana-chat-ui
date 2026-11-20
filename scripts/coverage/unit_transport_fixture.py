"""UNIT-only primary metadata and bundle bytes; no live GitHub/network evidence."""
from copy import deepcopy
import hashlib
import json
from github_binding import REPOSITORY,PIN_MARKER
from test_github_binding import UnitGitHub,PREFIX,HEAD,PINS as LEGACY_PINS
PINS=dict(LEGACY_PINS,source_snapshot=hashlib.sha256(b'{"UNIT": true}\n').hexdigest())


class StrictUnitGitHub(UnitGitHub):
    def __init__(self):
        super().__init__()
        self.attempt_jobs={}
        payload=json.loads(self.data[PREFIX+'/issues/comments/8']['body'][len(PIN_MARKER):])
        payload['schema']='root-coverage-transport-v3'
        payload['pins']=dict(PINS)
        for index,record in enumerate(payload['producers']):
            record.update(repository=REPOSITORY,job_id=500+index,upload_step_number=2,
                bundle_manifest_sha256=hashlib.sha256(b'UNIT manifest').hexdigest(),
                archive_sha256=hashlib.sha256(b'UNIT only').hexdigest())
            artifact=self.data[PREFIX+'/actions/artifacts/'+str(record['artifact_id'])]
            artifact.update(name=record['producer']+'-'+HEAD+'-run-'+str(record['run_id'])+'-attempt-1',
                digest='sha256:'+record['archive_sha256'],size_in_bytes=len(b'UNIT only'),
                created_at='2026-11-20T00:00:10Z',updated_at='2026-11-20T00:00:15Z')
            self.attempt_jobs[record['run_id']]={'id':record['job_id'],'run_id':record['run_id'],
                'head_sha':HEAD,'name':record['producer'],'status':'completed','conclusion':'success',
                'started_at':'2026-11-20T00:00:00Z','completed_at':'2026-11-20T00:00:30Z',
                'steps':[{'name':'Publish coverage producer bundle','number':2,'status':'completed',
                    'conclusion':'success','started_at':'2026-11-20T00:00:05Z','completed_at':'2026-11-20T00:00:20Z'}]}
        self.set_payload(payload)

    def payload(self):return json.loads(self.data[PREFIX+'/issues/comments/8']['body'][len(PIN_MARKER):])
    def set_payload(self,value):self.data[PREFIX+'/issues/comments/8']['body']=PIN_MARKER+json.dumps(value)
    def jobs_page(self,endpoint,page):
        run_id=int(endpoint.split('/runs/')[1].split('/')[0])
        attempt=int(endpoint.split('/attempts/')[1].split('/')[0])
        if attempt!=1:return {'total_count':1,'jobs':[]}
        return {'total_count':1,'jobs':[deepcopy(self.attempt_jobs[run_id])]}
