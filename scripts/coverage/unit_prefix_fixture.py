"""UNIT-only canonical catalog and Root Git blobs; no live evidence."""
import base64
import hashlib
from pathlib import Path
from github_binding import REPOSITORY
from unit_transport_fixture import StrictUnitGitHub,PREFIX,HEAD
from unit_canonical_fixture import UnitFixture
from unit_bundle_fixture import make_bundle,CONTEXT
from root_documents import blob_oid


class PrefixFixture:
    def __init__(self,root):
        self.root=Path(root);self.client=StrictUnitGitHub();self.f=UnitFixture(self.root,False)
        self.producer_files=[(str(path),path.read_bytes(),'100755' if path.stat().st_mode&0o100 else '100644') for path in sorted(self.f.origin.rglob('*')) if path.is_file()]
        plan_review=self.f.file('plan-review.md','UNIT independent plan review')
        receipt={'schema':'root-coverage-review-v1','candidate_head':HEAD,'base_head':'b'*40,
            'scope':'workspace/all-features','required_producers':['mac-workspace-all-features','native'],
            'draft_pr':'https://github.com/'+REPOSITORY+'/pull/7','source_snapshot':self.f.anchor['source_snapshot'],
            'anchor':self.f.anchor_record,'plan':self.f.plan_record,
            'reviews':{'anchor':self.f.anchor['review_evidence'],'plan':plan_review}}
        reviewed=self.f.file('receipt.json',receipt)
        references={'review_receipt':reviewed,'anchor':self.f.anchor_record,'source_snapshot':self.f.anchor['source_snapshot'],
            'plan':self.f.plan_record,'anchor_review':receipt['reviews']['anchor'],'plan_review':plan_review}
        self.catalog={};self.index={};self.pins={name:references[name]['sha256'] for name in ('review_receipt','anchor','source_snapshot','plan')}
        for name,record in references.items():
            raw=Path(record['path']).read_bytes();oid=blob_oid(raw)
            self.catalog[name]=dict(record,size=len(raw),blob_oid=oid)
            self.index[name]=dict(record,physical=record['path'])
            self.client.data[PREFIX+'/git/blobs/'+oid]={'sha':oid,'size':len(raw),'encoding':'base64','content':base64.b64encode(raw).decode()}
        self.archives={};payload=self.client.payload();payload.update(schema='root-coverage-transport-v4',pins=self.pins,documents=self.catalog,canonical_roots=[str(self.f.origin)])
        for record in payload['producers']:
            context=dict(CONTEXT,producer=record['producer'],job_key=record['producer'],run_id=record['run_id'],source_snapshot_sha256=self.pins['source_snapshot'])
            raw,digest,_=make_bundle(context,payloads=self.producer_files);self.archives[record['artifact_id']]=raw
            record.update(archive_sha256=hashlib.sha256(raw).hexdigest(),bundle_manifest_sha256=digest)
            self.client.data[PREFIX+'/actions/artifacts/'+str(record['artifact_id'])].update(digest='sha256:'+record['archive_sha256'],size_in_bytes=len(raw))
        self.client.set_payload(payload)
        self.staging=self.root/'tmp/coverage-required/transport/unit';self.output=self.root/'tmp/coverage-required/materialized/unit'

    def download(self,client,aid,destination,expected,**kwargs):
        raw=self.archives[aid];assert hashlib.sha256(raw).hexdigest()==expected
        with kwargs['directory'].create_file(destination.name) as target:target.write(raw)

    def binding(self):
        from github_binding import verify_complete_transport
        return verify_complete_transport(self.client,8,HEAD,self.pins)
