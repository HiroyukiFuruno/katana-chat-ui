"""UNIT v8 full Mac proof, not real Git/LLVM/API evidence."""
import base64
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shlex
import sys
from unit_v7_fixture import FullUnitFixture,UnitGit,V7Fixture,CODE_ROOT
from unit_transport_fixture import StrictUnitGitHub,PREFIX,HEAD as OLD_HEAD
from unit_bundle_fixture import CONTEXT
from common import artifact,source_modes
from capture import TRACE0,TRACE1,MAC_GATE
from reviewed_anchor import integer_totals
from mac_measurement import facts
from native_bootstrap import MARKER
from root_documents import blob_oid
from github_binding import REPOSITORY
from attempt_binding import instant


def augment_mac(f,head,threshold,run_id):
    root=f.workspace;out=f.origin;baseline=f.export(0 if threshold else 1)
    baseline_record=f.file('coverage.json',baseline)
    capture=json.loads((out/'capture.json').read_text())
    for row in capture['files']:
        path=Path(row['saved'])
        if path.suffix in ('.profraw','.profdata'):path.write_text('UNIT_PROFILE:'+str(0 if threshold else 1))
        row['sha256']=artifact(path)['sha256'];row['bytes']=path.stat().st_size
    argv=list(capture['original_export_argv'])
    if '-format=text' not in argv:argv.insert(2,'-format=text')
    capture['original_export_argv']=argv
    empty=f.file('empty-v8.stderr','')
    repeated=f.file('official-reexport-v8.json',{'exit':0,'stdout':baseline_record,'stderr':empty})
    run=json.loads((out/'run.json').read_text());commands={};guard=[str(root/'scripts/maintenance/cargo-guard'),'run','--','cargo']
    parent=root/'target';cohort=out.parent.name if out.name=='measurement' else out.name
    target=parent/'coverage-required'/cohort
    target_expected={
        'target-parent-init':[sys.executable,'-B',str(CODE_ROOT/'scripts/maintenance/init-cargo-target.py'),'--root',str(root),'--target-dir',str(parent)],
        'target-leaf-init':[sys.executable,'-B',str(CODE_ROOT/'scripts/maintenance/init-cargo-target.py'),'--root',str(root),'--target-dir',str(target)],
    }
    expected={**target_expected,'rustc':['rustc','-vV'],'cargo-llvm-cov':['cargo','llvm-cov','--version'],
        'metadata':guard+['metadata','--locked','--all-features','--no-deps','--format-version','1'],
        'trace0':guard+TRACE0,'trace1':guard+TRACE1,'mac-gate':guard+MAC_GATE,
        'json':guard+['llvm-cov','report','--json','--output-path',str(out/'coverage.json'),'--verbose'],
        **{name:[record['path'],'--version'] for name,record in f.anchor['tools'].items()}}
    time=instant('2026-11-20T00:00:02Z').timestamp()
    for index,(name,command) in enumerate(expected.items()):
        body=''
        if name=='rustc':body='\n'.join(label+': '+f.anchor['compiler'][key] for label,key in [('release','release'),('commit-hash','commit'),('LLVM version','llvm')])
        elif name=='cargo-llvm-cov':body='cargo-llvm-cov 0.9.4'
        elif name in f.anchor['tools']:body=f.anchor['tool_versions'][name]
        stdout=f.anchor['workspace_metadata'] if name=='metadata' else f.file('v8-'+name+'.stdout',body)
        stderr=f.file('v8-'+name+'.stderr',('Running `'+shlex.join(argv)+'`\n') if name=='json' else '')
        environment={'RUSTFLAGS':'-D warnings','RUSTUP_TOOLCHAIN':'1.100.1','KCU_IME_STATE_TRACE':name[-1] if name in ('trace0','trace1') else None,
            'CARGO_TARGET_DIR':str(parent if name=='target-parent-init' else target)}
        started=time+index/100
        commands[name]={'argv':command,'exit':threshold if name=='mac-gate' else 0,'stdout':stdout,'stderr':stderr,
            'environment':environment,'started_at':started,'finished_at':started+1/200}
    run.update(commands=commands,output=str(out),python=sys.executable,code_root=str(CODE_ROOT),targets={
        'parent_selected':str(parent),'parent':str(parent),'leaf':str(target),
        'commands':{name:commands[name] for name in target_expected},
    })
    run_record=f.file('run.json',run)
    capture.update(run=run_record,reexport=repeated)
    raw_capture=f.file('capture-original-v8.json',capture)
    f.anchor.update(baseline={'capture':raw_capture,'json':baseline_record},evidence=[run_record])
    f.anchor['expected']['totals']=integer_totals(baseline['data'][0])
    context={'producer':'mac-workspace-all-features','repository':REPOSITORY,'candidate_head':head,'run_id':run_id,'run_attempt':1,'job_key':'mac-workspace-all-features'}
    invocation=f.file('capture-invocation.json',{'schema':'fresh-mac-capture-invocation-v1','argv':[sys.executable,'-B',str(root/'scripts/coverage/capture.py'),'--output',str(out)],
        'exit':threshold,'stdout':empty,'stderr':empty,'measurement_output':str(out),'context':context})
    measurement=f.file('mac-measurement.json',facts(f.anchor,invocation))
    bound=f.file('measured-capture.json',dict(capture,measurement=measurement,invocation=invocation,original_capture=raw_capture))
    f.anchor['baseline']['capture']=bound;f.anchor_record=f.file('anchor.json',f.anchor)
    f.plan.update(baseline=f.anchor['baseline'],anchor=f.anchor_record)
    producer=f.plan['producers'][0]
    producer['objects']=[{'path':row['saved'],'sha256':row['sha256']} for row in capture['files'] if not row['saved'].endswith(('.profraw','.profdata'))]
    producer['profiles']=[{'path':row['saved'],'sha256':row['sha256']} for row in capture['files'] if row['saved'].endswith('.profraw')]
    producer['auxiliary_profiles']=[{'path':row['saved'],'sha256':row['sha256']} for row in capture['files'] if row['saved'].endswith('.profdata')]
    producer['evidence']=bound
    for name in ('source-before.json','source-after.json'):
        value=json.loads((out/'native'/name).read_text());value['reviewed_anchor']=f.anchor_record;f.file('native/'+name,value)
    native=json.loads((out/'native/run-manifest.json').read_text());native['evidence']=[artifact(Path(r['path'])) for r in native['evidence']]
    f.plan['producers'][1]['evidence']=[f.file('native/run-manifest.json',native)]
    f.plan_record=f.file('plan.json',f.plan)


class V8FullUnitFixture(FullUnitFixture):
    evidence_name='measurement'


class V8Fixture(V7Fixture):
    def __init__(self,root,threshold=1):
        self.root=Path(root);self.client=StrictUnitGitHub();self.f=V8FullUnitFixture(self.root,False)
        self.git=UnitGit(self.f.workspace,self.f.snapshot);self.head=self.git.head
        def replace(value):
            if isinstance(value,dict):return {k:replace(v) for k,v in value.items()}
            if isinstance(value,list):return [replace(v) for v in value]
            return value.replace(OLD_HEAD,self.head) if isinstance(value,str) else value
        self.client.data=replace(self.client.data);self.client.attempt_jobs=replace(self.client.attempt_jobs)
        augment_mac(self.f,self.head,threshold,self.client.payload()['producers'][0]['run_id'])
        self.catalog={};self.index={};self.archives={}
        review={'schema':'root-coverage-review-v1','candidate_head':self.head,'base_head':'b'*40,'scope':'workspace/all-features',
            'required_producers':['mac-workspace-all-features','native'],'draft_pr':'https://github.com/'+REPOSITORY+'/pull/7',
            'anchor':self.f.anchor_record,'source_snapshot':self.f.anchor['source_snapshot'],'plan':self.f.plan_record,
            'reviews':{'anchor':self.f.anchor['review_evidence'],'plan':self.f.file('plan-review.md','UNIT independent plan review')}}
        receipt=self.f.file('receipt.json',review)
        refs={'review_receipt':receipt,'anchor':self.f.anchor_record,'source_snapshot':self.f.anchor['source_snapshot'],'plan':self.f.plan_record,
            'anchor_review':review['reviews']['anchor'],'plan_review':review['reviews']['plan']}
        for name,record in refs.items():
            raw=Path(record['path']).read_bytes();oid=blob_oid(raw);self.catalog[name]=dict(record,size=len(raw),blob_oid=oid);self.index[name]=dict(record,physical=record['path'])
            self.client.data[PREFIX+'/git/blobs/'+oid]={'sha':oid,'size':len(raw),'encoding':'base64','content':base64.b64encode(raw).decode()}
        self.pins={name:refs[name]['sha256'] for name in ('review_receipt','anchor','source_snapshot','plan')}
        payload=self.client.payload();payload['candidate_head']=self.head;mac=payload['producers'][0];mac['upload_step_number']=8
        self.producer_files=[(str(path),path.read_bytes(),'100755' if path.stat().st_mode&0o100 else '100644')
            for path in sorted([*self.f.origin.rglob('*'),*self.f.workspace.rglob('*')]) if path.is_file() and '.git' not in path.parts
            and not path.is_relative_to(self.f.origin/'native') and path.name not in {'plan.json','receipt.json','plan-review.md'}]
        self.bundle(mac,self.producer_files,self.f.anchor['source_snapshot']['sha256'])
        job=self.client.attempt_jobs[mac['run_id']];job['conclusion']='failure' if threshold else 'success'
        self.client.data[PREFIX+'/actions/runs/'+str(mac['run_id'])]['conclusion']=job['conclusion']
        job['steps']=[{'name':name,'number':number,'status':'completed','conclusion':outcome,
            'started_at':'2026-11-20T00:00:'+start+'Z','completed_at':'2026-11-20T00:00:'+end+'Z'}
            for name,number,outcome,start,end in [('Fresh Mac execution and official reexport',5,job['conclusion'],'01','04'),
                ('Validate complete Mac measurement',6,'success','04','05'),('Stage source-preserving producer bundle',7,'success','05','06'),
                ('Publish coverage producer bundle',8,'success','06','20')]]
        self.bootstrap_payload={'schema':'root-native-bootstrap-v2','repository':REPOSITORY,'pr':7,'candidate_head':self.head,
            'pins':{'anchor':self.f.anchor_record['sha256'],'source_snapshot':self.f.anchor['source_snapshot']['sha256']},
            'documents':{name:self.catalog[name] for name in ('anchor','source_snapshot','anchor_review')},'mac_producer':mac,
            'canonical_roots':sorted([str(self.f.workspace),str(self.f.origin)]),'canonical_workspace':str(self.f.workspace),'canonical_cargo':'/UNIT/cargo'}
        comment=deepcopy(self.client.data[PREFIX+'/issues/comments/8']);comment.update(id=18,body=MARKER+json.dumps(self.bootstrap_payload))
        self.client.data[PREFIX+'/issues/comments/18']=comment;self.final_payload=payload
        super().finalize_transport()
        final=self.client.payload();final['schema']='root-coverage-transport-v6';self.client.set_payload(final)
        self.staging=self.root/'tmp/coverage-required/transport/unit';self.output=self.root/'tmp/coverage-required/materialized/unit'
