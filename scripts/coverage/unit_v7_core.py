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


class FullUnitFixture(UnitFixture):
    def file(self,name,value):
        if name=='native/floem-surface.json':value=(self.workspace/'scripts/coverage/native/floem-surface.json').read_text()
        if name=='source.json':
            source_roots = ('scripts/coverage', 'scripts/verification')
            for path in sorted([path for root in source_roots for path in (CODE_ROOT/root).rglob('*')] + [*(CODE_ROOT/'.github/workflows').glob('*.yml'),*[CODE_ROOT/name for name in ('scripts/maintenance/cargo-guard','scripts/maintenance/cargo-guard.py','scripts/maintenance/init-cargo-target.py','scripts/screenshot/linux/run-xvfb.sh','scripts/screenshot/linux/run-window-manager.sh','scripts/hooks/dispatch.py','Justfile')]]):
                if not path.is_file() or path.suffix=='.pyc':continue
                relative=str(path.relative_to(CODE_ROOT));target=self.workspace/relative
                target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,target)
                value[relative]=hashlib.sha256(target.read_bytes()).hexdigest()
        return super().file(name,value)

    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        modes=self.file('modes.json',source_modes(self.workspace,self.snapshot))
        empty=self.file('empty.log','');plugin=self.file('tools/cargo-llvm-cov','UNIT plugin')
        commands={}
        for name,flags,trace in [('trace0',TRACE0,'0'),('trace1',TRACE1,'1'),('mac-gate',MAC_GATE,None)]:
            commands[name]={'argv':[str(self.workspace/'scripts/maintenance/cargo-guard'),'run','--','cargo',*flags],
                'exit':0,'environment':{'KCU_IME_STATE_TRACE':trace},'stdout':empty,'stderr':empty}
        run={'canonical_cargo':'/UNIT/cargo','schema':'fresh-mac-coverage-run-v1','base_head':'b'*40,'source_state':'worktree','release_admission':False,
            'source_snapshot':self.anchor['source_snapshot'],'source_after':self.anchor['source_snapshot'],
            'workspace_metadata':self.anchor['workspace_metadata'],'source_modes':modes,
            'cargo_llvm_cov_binary':plugin,'commands':commands}
        run_record=self.file('run.json',run)
        reexport=self.file('reexport.json',{'exit':0,'stdout':self.anchor['baseline']['json'],'stderr':empty})
        capture=json.loads((self.origin/'capture.json').read_text());capture.update(run=run_record,reexport=reexport)
        self.anchor['baseline']['capture']=self.file('capture.json',capture)
        self.anchor_record=self.file('anchor.json',self.anchor)
        self.plan.update(baseline=self.anchor['baseline'],anchor=self.anchor_record)
        self.plan['producers'][0]['evidence']=self.anchor['baseline']['capture']
        for name in ('source-before.json','source-after.json'):
            path=self.origin/'native'/name;identity=json.loads(path.read_text());identity['reviewed_anchor']=self.anchor_record
            self.file('native/'+name,identity)
        manifest=json.loads((self.origin/'native/run-manifest.json').read_text())
        manifest['evidence']=[artifact(Path(item['path'])) for item in manifest['evidence']]
        native_record=self.file('native/run-manifest.json',manifest);self.plan['producers'][1]['evidence']=[native_record]
        self.plan_record=self.file('plan.json',self.plan)
        self.relocate_unit_evidence()

    def relocate_unit_evidence(self):
        """UNIT creation only: emit disjoint workspace/evidence roots before pins."""
        original=self.origin;destination=original/getattr(self,'evidence_name','evidence-root');destination.mkdir()
        for path in list(original.iterdir()):
            if path not in (self.workspace,destination):shutil.move(str(path),destination/path.name)
        def translate(value):
            if not isinstance(value,str) or not value.startswith(str(original)+'/'):return value
            path=Path(value)
            if path.is_relative_to(self.workspace) or path.is_relative_to(destination):return value
            return str(destination/path.relative_to(original))
        refreshed=set();visiting=set()
        def refresh(path):
            if path in refreshed or path.is_relative_to(self.workspace):return
            assert path not in visiting,'UNIT accidental fixture cycle'
            visiting.add(path)
            if path.suffix=='.json':
                try:value=json.loads(path.read_text())
                except ValueError:value=None
                if value is not None:
                    changed=walk(value)
                    if changed!=value:path.write_text(json.dumps(changed,sort_keys=True))
            visiting.remove(path);refreshed.add(path)
        def walk(value):
            if isinstance(value,dict):
                result={key:walk(child) for key,child in value.items()}
                if set(result)=={'path','sha256'}:
                    target=Path(result['path'])
                    if target.is_relative_to(destination) or target.is_relative_to(self.workspace):
                        refresh(target);result['sha256']=artifact(target)['sha256']
                return result
            if isinstance(value,list):return [walk(item) for item in value]
            return translate(value)
        for path in sorted(destination.rglob('*.json')):refresh(path)
        self.origin=destination;self.physical=destination
        self.anchor=json.loads((destination/'anchor.json').read_text());self.anchor_record=artifact(destination/'anchor.json')
        self.plan=json.loads((destination/'plan.json').read_text())
        for producer in self.plan['producers']:producer['source_snapshot_sha256']=self.anchor['source_snapshot']['sha256']
        self.plan_record=self.file('plan.json',self.plan)


def object_oid(kind,raw):return hashlib.sha1(kind.encode()+b' '+str(len(raw)).encode()+b'\0'+raw).hexdigest()


class UnitGit:
    def __init__(self,workspace,snapshot):
        self.workspace=Path(workspace);self.objects={};self.tree={};groups={}
        for name in sorted(snapshot):
            raw=(self.workspace/name).read_bytes();oid=object_oid('blob',raw);self.objects[oid]=('blob',raw)
            mode='100755' if (self.workspace/name).stat().st_mode&0o100 else '100644';self.tree[name]={'mode':mode,'oid':oid}
            current=groups
            for part in name.split('/')[:-1]:current=current.setdefault(part,{})
            current[name.split('/')[-1]]=(mode,oid)
        def tree(group):
            raw=b''
            for name,item in sorted(group.items()):
                mode,oid=('40000',tree(item)) if isinstance(item,dict) else item
                raw+=mode.encode()+b' '+name.encode()+b'\0'+bytes.fromhex(oid)
            oid=object_oid('tree',raw);self.objects[oid]=('tree',raw);return oid
        self.tree_id=tree(groups);commit=b'tree '+self.tree_id.encode()+b'\nauthor UNIT <unit@example.invalid> 0 +0000\ncommitter UNIT <unit@example.invalid> 0 +0000\n\nUNIT fixture\n'
        self.head=object_oid('commit',commit);self.objects[self.head]=('commit',commit)
        git=self.workspace/'.git';(git/'objects').mkdir(parents=True);(git/'HEAD').write_text(self.head+'\n')
        (git/'objects/UNIT-fixture-only').write_text('This is not a real Git objectstore. subprocess responses are fixture-only.\n')
        self.calls=[];self.dirty=False

    def run(self,argv,input=None,**kwargs):
        self.calls.append((list(argv),kwargs));index=argv.index('core.untrackedCache=false')+1;args=argv[index:]
        assert str(self.workspace)==str(kwargs['cwd'])
        assert '--git-dir='+str(self.workspace/'.git') in argv and '--work-tree='+str(self.workspace) in argv
        assert kwargs['env']['GIT_OPTIONAL_LOCKS']=='0' and kwargs['env']['GIT_NO_REPLACE_OBJECTS']=='1'
        assert 'GIT_DIR' not in kwargs['env'] and 'GIT_WORK_TREE' not in kwargs['env']
        if args==['rev-parse','HEAD']:out=(self.head+'\n').encode()
        elif args==['status','--porcelain','--untracked-files=all']:out=b' M UNIT\n' if self.dirty else b''
        elif args==['ls-files','--cached','--others','--exclude-standard','-z']:out=('\0'.join(sorted(self.tree))+'\0').encode()
        elif args==['ls-tree','-rz','--full-tree',self.head]:out=b''.join((r['mode']+' blob '+r['oid']+'\t'+name+'\0').encode() for name,r in sorted(self.tree.items()))
        elif args==['rev-parse',self.head+'^{tree}']:out=(self.tree_id+'\n').encode()
        elif args==['cat-file','--batch']:
            out=b''
            for oid in input.decode().splitlines():
                kind,raw=self.objects[oid];out+=oid.encode()+b' '+kind.encode()+b' '+str(len(raw)).encode()+b'\n'+raw+b'\n'
        else:raise AssertionError('unexpected UNIT Git argv: '+repr(args))
        return subprocess.CompletedProcess(argv,0,out,b'')
