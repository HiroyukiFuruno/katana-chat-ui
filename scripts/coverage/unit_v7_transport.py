"""UNIT-only source/code/Git objectstore/primary metadata; no real Git or LLVM."""
import base64
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from unittest.mock import patch
from common import artifact,source_modes
from unit_canonical_fixture import UnitFixture
from unit_prefix_fixture import PrefixFixture
from unit_transport_fixture import PREFIX,HEAD as OLD_HEAD
from unit_bundle_fixture import CONTEXT,make_bundle
from root_documents import blob_oid
from github_binding import PIN_MARKER,REPOSITORY
from native_bootstrap import MARKER
from capture import TRACE0,TRACE1,MAC_GATE

CODE_ROOT=Path(__file__).resolve().parents[2]
from unit_v7_core import FullUnitFixture, UnitGit
class V7Fixture(PrefixFixture):
    def __init__(self,root,mutate=None):
        class SelectedFixture(FullUnitFixture):
            def __init__(selected,*args,**kwargs):
                super().__init__(*args,**kwargs)
                if mutate is not None:mutate(selected)
        with patch('unit_prefix_fixture.UnitFixture',SelectedFixture):super().__init__(root)
        self.git=UnitGit(self.f.workspace,self.f.snapshot);self.head=self.git.head
        # Candidate HEAD is a real UNIT-computed Git object ID, not an invented a*40.
        def replace(value):
            if isinstance(value,dict):return {k:replace(v) for k,v in value.items()}
            if isinstance(value,list):return [replace(v) for v in value]
            if isinstance(value,str):return value.replace(OLD_HEAD,self.head)
            return value
        self.client.data=replace(self.client.data);self.client.attempt_jobs=replace(self.client.attempt_jobs)
        self.producer_files=[(str(path),path.read_bytes(),'100755' if path.stat().st_mode&0o100 else '100644') for path in sorted([*self.f.origin.rglob('*'),*self.f.workspace.rglob('*')])
            if path.is_file() and '.git' not in path.parts and not path.is_relative_to(self.f.origin/'native') and path.name not in {'plan.json','receipt.json','plan-review.md'}]
        payload=self.client.payload();payload['candidate_head']=self.head
        source_sha=self.f.anchor['source_snapshot']['sha256'];mac=payload['producers'][0]
        self.bundle(mac,self.producer_files,source_sha)
        bootstrap={'schema':'root-native-bootstrap-v1','repository':REPOSITORY,'pr':7,'candidate_head':self.head,
            'pins':{'anchor':self.f.anchor_record['sha256'],'source_snapshot':source_sha},
            'documents':{name:self.catalog[name] for name in ('anchor','source_snapshot','anchor_review')},
            'mac_producer':mac,'canonical_roots':[str(self.f.origin)],'canonical_workspace':str(self.f.workspace),
            'canonical_cargo':'/UNIT/cargo'}
        # Workspace is an exact root; other immutable evidence resides in a disjoint root.
        bootstrap['canonical_roots']=sorted([str(self.f.workspace),str(self.f.origin)])
        # The UNIT install fixture uses a separate explicit canonical evidence root below.
        self.bootstrap_payload=bootstrap
        comment=deepcopy(self.client.data[PREFIX+'/issues/comments/8']);comment.update(id=18,body=MARKER+json.dumps(bootstrap));self.client.data[PREFIX+'/issues/comments/18']=comment
        self.final_payload=payload
        self.finalize_transport()

    def finalize_transport(self):
        from execution_authority import GitAuthority
        from native_bootstrap import verify_bootstrap
        with patch('execution_authority.subprocess.run',side_effect=self.git.run):
            authority=GitAuthority(self.f.workspace,self.head)
            candidate=authority.bind(self.f.snapshot,source_modes(self.f.workspace,self.f.snapshot))
        bootstrap=verify_bootstrap(self.client,18,self.head)
        ready={'schema':'coverage-native-bootstrap-ready-v1','binding':bootstrap,'candidate':candidate,
            'source_modes':source_modes(self.f.workspace,self.f.snapshot),
            'reviewed_anchor':self.f.anchor_record,'source_snapshot':self.f.anchor['source_snapshot'],
            'io_bindings':'/UNIT/fake-physical-bindings.json','io_bindings_sha256':'f'*64,'formal_admission':False}
        receipt=self.f.file('native/bootstrap-receipt.json',ready)
        manifest=json.loads((self.f.origin/'native/run-manifest.json').read_text());manifest['evidence'].append(receipt)
        self.f.file('native/run-manifest.json',manifest)
        from unit_native_roles import rebind_unit_execution
        rebind_unit_execution(self.f.origin/'native',self.f.workspace,self.f.workspace/'tmp/coverage-required/native/123-1')
        manifest_record=artifact(self.f.origin/'native/run-manifest.json')
        self.f.plan['producers'][1]['evidence']=[manifest_record];self.f.plan_record=self.f.file('plan.json',self.f.plan)
        review=json.loads((self.f.origin/'receipt.json').read_text());review.update(candidate_head=self.head,plan=self.f.plan_record)
        review_record=self.f.file('receipt.json',review)
        refs={'review_receipt':review_record,'anchor':self.f.anchor_record,'source_snapshot':self.f.anchor['source_snapshot'],
            'plan':self.f.plan_record,'anchor_review':review['reviews']['anchor'],'plan_review':review['reviews']['plan']}
        for name,record in refs.items():
            raw=Path(record['path']).read_bytes();oid=blob_oid(raw)
            self.catalog[name]=dict(record,size=len(raw),blob_oid=oid);self.index[name]=dict(record,physical=record['path'])
            self.client.data[PREFIX+'/git/blobs/'+oid]={'sha':oid,'size':len(raw),'encoding':'base64','content':base64.b64encode(raw).decode()}
        self.pins={name:refs[name]['sha256'] for name in ('review_receipt','anchor','source_snapshot','plan')}
        payload=self.final_payload;payload.update(schema='root-coverage-transport-v5',pins=self.pins,documents=self.catalog,
            canonical_roots=sorted([str(self.f.origin),str(self.f.workspace)]),
            bootstrap={'comment_id':18,'body_sha256':bootstrap['comment_body_sha256']})
        native=payload['producers'][1]
        native_files=[(str(path),path.read_bytes(),'100755' if path.stat().st_mode&0o100 else '100644')
            for path in sorted([*self.f.workspace.rglob('*'),*self.f.origin.rglob('*')])
            if path.is_file() and '.git' not in path.parts and (path.is_relative_to(self.f.workspace)
                or path.is_relative_to(self.f.origin/'native') or str(path)==self.f.anchor['source_snapshot']['path']
                or path.is_relative_to(self.f.origin/'tools'))]
        self.bundle(native,native_files,self.f.anchor['source_snapshot']['sha256'])
        run=self.client.data[PREFIX+'/actions/runs/'+str(native['run_id'])];run.update(event='workflow_dispatch',pull_requests=[])
        self.client.set_payload(payload)


    def bundle(self,record,files,source_sha):
        context=dict(CONTEXT,producer=record['producer'],job_key=record['producer'],run_id=record['run_id'],candidate_head=self.head,source_snapshot_sha256=source_sha)
        raw,digest,_=make_bundle(context,payloads=files);self.archives[record['artifact_id']]=raw
        record.update(archive_sha256=hashlib.sha256(raw).hexdigest(),bundle_manifest_sha256=digest)
        self.client.data[PREFIX+'/actions/artifacts/'+str(record['artifact_id'])].update(name=record['producer']+'-'+self.head+'-run-'+str(record['run_id'])+'-attempt-1',digest='sha256:'+record['archive_sha256'],size_in_bytes=len(raw))


def narrow_fixture(f,*,lock=None,member=False):
    if lock is not None:f.snapshot.pop(lock)
    source=f.file('source.json',f.snapshot)
    modes=json.loads((f.origin/'modes.json').read_text()) if (f.origin/'modes.json').exists() else source_modes(f.workspace,f.snapshot)
    modes={name:value for name,value in modes.items() if name in f.snapshot}
    mode_record=f.file('source-modes-v7.json',modes)
    run=json.loads((f.origin/'run.json').read_text());run.update(source_snapshot=source,source_after=source,source_modes=mode_record)
    run_record=f.file('run.json',run)
    capture=json.loads((f.origin/'capture.json').read_text());capture['run']=run_record
    capture_record=f.file('capture.json',capture)
    f.anchor.update(source_snapshot=source,baseline=dict(f.anchor['baseline'],capture=capture_record),evidence=[run_record])
    f.anchor['expected']['source_count']=len(f.snapshot)
    if member:f.anchor['workspace_manifests']=f.anchor['workspace_manifests'][:-1]
    f.anchor_record=f.file('anchor.json',f.anchor)
    for name in ('source-before.json','source-after.json'):
        identity=json.loads((f.origin/'native'/name).read_text())
        identity.update(files=f.snapshot,locks={name:value for name,value in f.snapshot.items() if name.endswith('Cargo.lock')},source_snapshot=source,reviewed_anchor=f.anchor_record)
        f.file('native/'+name,identity)
    manifest=json.loads((f.origin/'native/run-manifest.json').read_text());manifest.update(source_snapshot=source)
    manifest['evidence']=[artifact(Path(record['path'])) for record in manifest['evidence']]
    native=f.file('native/run-manifest.json',manifest)
    f.plan.update(anchor=f.anchor_record,source_snapshot=source,baseline=f.anchor['baseline'])
    for producer in f.plan['producers']:producer['source_snapshot_sha256']=source['sha256']
    f.plan['producers'][0]['evidence']=capture_record;f.plan['producers'][1]['evidence']=[native]
    f.plan_record=f.file('plan.json',f.plan)


def generate_unit_native_run(f,argv,workspace):
    """Fake native subprocess boundary only; not native/LLVM execution evidence."""
    from io_paths import load_io
    from artifacts import save_json
    io=load_io(argv[argv.index('--io-bindings')+1],argv[argv.index('--io-bindings-sha256')+1])
    logical=Path(argv[3]);physical=io.physical(logical);physical.mkdir(parents=True)
    original=f.f.origin/'native'
    for source in original.rglob('*'):
        if not source.is_file() or source.name in {'bootstrap-receipt.json','run-manifest.json'}:continue
        target=physical/source.relative_to(original);target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
    for name in ('source-before.json','source-after.json'):
        value=json.loads((physical/name).read_text());value['git_head']=f.head
        (physical/name).write_text(json.dumps(value))
    save_json(logical/'native-volume-result.json',
              {'schema':'kcu-native-volumes-v1','cohort':'123-1','created':[],'removed':[],
               'state':'finished'},io=io)
    save_json(logical/'native-artifacts-saved.json',[],io=io)
    image=argv[argv.index('--image-id')+1]
    receipt=io.physical(argv[argv.index('--image-receipt')+1])
    assert hashlib.sha256(receipt.read_bytes()).hexdigest()==argv[argv.index('--image-receipt-sha256')+1]
    assert json.loads(receipt.read_text())['image_id']==image
    shutil.copyfile(receipt,physical/'image-build-receipt.json')
    def rewrite(value):
        if isinstance(value,dict):return {k:rewrite(v) for k,v in value.items()}
        if isinstance(value,list):return [rewrite(v) for v in value]
        if isinstance(value,str) and value.startswith(str(original)+'/'):return str(logical/Path(value).relative_to(original))
        return value
    manifest=rewrite(json.loads((original/'run-manifest.json').read_text()))
    manifest['evidence']=[artifact(logical/Path(record['path']).name,io=io) for record in manifest['evidence'] if not record['path'].endswith('/bootstrap-receipt.json')]
    save_json(logical/'run-manifest.json',manifest,io=io)
    producer=rewrite(f.f.plan['producers'][1]);producer['evidence']=[artifact(logical/'run-manifest.json',io=io)]
    save_json(logical/'producer.json',producer,io=io)


class UnitArchiveHTTP:
    """Only the HTTP transport boundary is mocked; production download code runs."""
    def __init__(self,fixture):self.fixture=fixture;self.requests=[]
    def open(self,request,**kwargs):
        import io
        import re
        import urllib.error
        url=request.full_url;self.requests.append(url)
        primary=re.fullmatch('https://api.github.com/repos/yukiyukiyukihiro/katana-chat-ui/actions/artifacts/([0-9]+)/zip',url)
        if primary:
            location='https://unit.blob.core.windows.net/'+primary[1]+'.zip'
            raise urllib.error.HTTPError(url,302,'UNIT only redirect',{'Location':location},None)
        storage=re.fullmatch(r'https://unit.blob.core.windows.net/([0-9]+)\.zip',url)
        assert storage is not None and not request.has_header('Authorization')
        raw=self.fixture.archives[int(storage[1])];response=io.BytesIO(raw)
        response.status=200;response.headers={'Content-Length':str(len(raw))}
        return response
