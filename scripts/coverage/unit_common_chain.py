"""UNIT-only complete two-OS cohort; every object/profile/API/Git response is fake."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
from common import artifact,source_modes
from unit_measurement_v2 import complete_fixture
from unit_native_roles import native_fixture,IMAGE
from unit_v7_fixture import UnitGit,CODE_ROOT
from cohort_origin import code_names,ENTRYPOINTS
from execution_authority import file_identity,GitAuthority
from unittest.mock import patch
from native_stages import execution_paths,stage_argv
from tool_authority import ToolAuthority
from github_binding import REPOSITORY
from chain_context import PREFIX,REQUIRED,STEPS,UPLOAD


class EngineFixture:
    def __init__(self,root,ci=False):
        self.f,self.run,self.capture=complete_fixture(root);f=self.f
        source_path=Path(f.anchor['source_snapshot']['path'])
        source_path.write_text(json.dumps(f.snapshot,ensure_ascii=False,indent=2)+'\n')
        source_record=artifact(source_path);f.anchor['source_snapshot']=source_record
        self.run['source_snapshot']=source_record;self.run['source_after']=source_record
        self.git=UnitGit(f.workspace,f.snapshot);self.run['base_head']=self.git.head
        self.context=PrimaryFixture().context if ci else None
        if ci:self.context.update(source_head=self.git.head,workflow_sha=self.git.head,event_sha=self.git.head,run_head_sha=self.git.head,run_id=123,run_attempt=1)
        self.capture['run']=f.file('measurement-run-v2.json',self.run)
        f.anchor['baseline']['capture']=f.file('measurement-capture-v2.json',self.capture)
        f.anchor_record=f.file('anchor.json',f.anchor)
        self.producer=native_fixture(f,f.anchor['source_snapshot'])
        native=f.origin/'native';manifest=json.loads((native/'run-manifest.json').read_text())
        links={Path(row['path']).name:row for row in manifest['evidence']}
        (native/'focus-source.json').write_bytes(source_path.read_bytes());links['focus-source.json']=artifact(native/'focus-source.json')
        def put(name,value):
            record=f.file('native/'+name,value);links[name]=record;return record
        modes=source_modes(f.workspace,f.snapshot)
        origin={'schema':'coverage-executing-code-v1','kind':'workflow-git' if ci else 'local-worktree','code_root':str(CODE_ROOT),
            'code_commit':self.git.head,'source_snapshot':f.anchor['source_snapshot'],
            'scripts':{name:file_identity(CODE_ROOT/name) for name in sorted(code_names(f.snapshot))},
            'entrypoints':{name:file_identity(CODE_ROOT/name) for name in sorted(ENTRYPOINTS)}}
        put('code-origin.json',origin)
        with patch('execution_authority.subprocess.run',side_effect=self.git.run):
            execution_binding=GitAuthority(f.workspace,self.git.head).bind(f.snapshot,modes)
        put('execution-source.json',{'schema':'coverage-execution-source-v1','subject_root':str(f.workspace),
            'source_snapshot':f.anchor['source_snapshot'],'base_head':self.git.head,'candidate_head':self.git.head,
            'binding':execution_binding})
        for name in ('source-before.json','source-after.json'):
            value=json.loads((native/name).read_text());value['git_head']=self.git.head;put(name,value)
        env=json.loads((native/'build-environment.json').read_text());env['__CARGO_LLVM_COV_RUSTC_WRAPPER_CRATE_NAMES']+=',kcu_storybook';put('build-environment.json',env)
        paths=execution_paths(str(f.workspace),str(f.workspace/'tmp/coverage-required/native/123-1'),'123-1',str(CODE_ROOT))
        put('execution-paths.json',paths)
        receipt=json.loads((native/'snapshot-receipt.json').read_text());receipt.update(source_path=paths['output']+'/focus-binary/native_focus_contract',snapshot_path=paths['snapshot']+'/native_focus_contract');put('snapshot-receipt.json',receipt)
        focus=json.loads((native/'focus-execution-manifest.json').read_text());focus.update(schema='floem-focus-native-execution-v3',code_origin={'container_path':'/artifacts/code-origin.json','sha256':links['code-origin.json']['sha256']})
        for row in focus['files'].values():row['container_path']=row['container_path'].replace('/workspace/scripts/','/tools/scripts/')
        seal=put('focus-execution-manifest.json',focus)['sha256']
        for name in ('seal-before.json','seal-after.json'):
            value=json.loads((native/name).read_text());value['external_manifest_sha256']=seal;put(name,value)
        for stage in ('init','fetch','build','probe','focus','export'):
            name='volume-init.log.result.json' if stage=='init' else 'container-'+stage+'.log.result.json'
            put(name,{'argv':stage_argv(stage,paths,IMAGE,str(f.workspace),'/UNIT/cargo',seal=seal,source_sha=f.anchor['source_snapshot']['sha256']),'exit':0})
        story=json.loads((native/'storybook-probe-result.json').read_text());old=story['profiles'][0]
        old_path=native/'native-profiles'/Path(old['path']).name;new_name=old_path.name.replace('storybook-','storybook-smoke-',1);old_path.rename(old_path.with_name(new_name))
        old['path']='/artifacts/native-profiles/'+new_name
        for row in self.producer['profiles']:
            if Path(row['path']).name==old_path.name:row.update(artifact(old_path.with_name(new_name)))
        smoke=deepcopy(story);smoke.update(case='smoke',LLVM_PROFILE_FILE='/artifacts/native-profiles/storybook-smoke-%p-%m.profraw')
        live=deepcopy(smoke);live.update(case='interactive',argv=[story['argv'][0]],pid=story['pid']+1,LLVM_PROFILE_FILE='/artifacts/native-profiles/storybook-interactive-%p-%m.profraw')
        new=f.file('native/native-profiles/storybook-interactive-'+str(live['pid'])+'-123_0.profraw','UNIT_PROFILE:1')
        live['profiles']=[dict(old,path='/artifacts/native-profiles/'+Path(new['path']).name,sha256=new['sha256'],size=Path(new['path']).stat().st_size)]
        frames=[]
        for i in range(2):
            name=str(i).zfill(4)+'.png';record=f.file('native/storybook-interactive-frames/'+name,'UNIT PNG bytes, not a real capture')
            frames.append({'path':'/artifacts/storybook-interactive-frames/'+name,'sha256':record['sha256'],'width':1280,'height':900,'colors':2,'signature':'UNIT stable'})
        live['lifecycle']={'timeout_seconds':30,'normal_close':True,'exit':0,'close':{'protocol':'WM_DELETE_WINDOW','delivered':True,'pid':live['pid']},'paint_observations':frames}
        probe=f.file('native/storybook-presentation-probes/0000.png','UNIT first presentation')
        live['lifecycle']['presentation_probes']=[dict(frames[0],
            path='/artifacts/storybook-presentation-probes/0000.png',sha256=probe['sha256'])]
        story.update(argv=[story['argv'][0]],cases=[smoke,live],profiles=smoke['profiles']+live['profiles'])
        put('storybook-probe-result.json',story);self.producer['profiles'].append(new)
        indexed=Path(self.producer['auxiliary_profiles'][0]['path']);indexed.write_text('UNIT_PROFILE:6');self.producer['auxiliary_profiles']=[artifact(indexed)]
        focused=json.loads((native/'focus-probe-result.json').read_text())
        for case in focused['cases']:
            start=case['started_at']
            case['input_point']={'x':100,'y':264}
            case['window_geometry']={'WIDTH':'1280','HEIGHT':'900'}
            case['expected_composer']={'x':0,'y':156,'width':200,'height':88}
            case['real_view_bounds']=[{'value':{'name':'chat','geometry_source':'compute-layout-window-origin',
                'x0':0,'y0':0,'x1':1280,'y1':836,'layout_x0':0,'layout_y0':64,'layout_x1':1280,'layout_y1':900}}]
            query={'selection':'CLIPBOARD','owner':0,'display':':99','observed_at':start+0.1}
            case['clipboard_noowner']={'selection':'CLIPBOARD','before':query,'after':dict(query,observed_at=start+0.4),
                'key':'ctrl+v','input_fence':start+0.2,'key_finished_at':start+0.21,
                'pointer_started_at':start+0.22,'pointer_finished_at':start+0.25,'pointer_before_seq':1,
                'pointer_window_point':{'x':101,'y':264},'pointer_view_origin':{'x':0,'y':64},
                'pointer_ack':{'kind':'sdk-pointer-move','at':start+0.24,'value':{'x':101,'y':200}},'quit_observations':[],
                'before_seq':1,'after_frame':{'source':'floem-kuc-runtime-frame','seq':2,'marked':False,'observed_at':start+0.3},
                'draft_before':[],'draft_after':[],'actions_before':[],'actions_after':[],'error_branch_measured':False}
            case['clipboard_noowner']['latest_frame']=dict(case['clipboard_noowner']['after_frame'])
        put('focus-probe-result.json',focused);put('focus-results.json',focused['cases'])
        manifest['profiles']=self.producer['profiles'];manifest['evidence']=list(links.values())
        self.producer['evidence']=[f.file('native/run-manifest.json',manifest)]
        self.native_record=f.file('native/producer.json',self.producer)
        for row in f.anchor['tools'].values():Path(row['path']).chmod(0o755)
        self.tools=ToolAuthority({name:row['path'] for name,row in f.anchor['tools'].items()},f.anchor['tool_versions'],'UNIT-linux')
        self.sysroot=Path(root)/'UNIT-installed-linux-sysroot';self.linux_bin=self.sysroot/'lib/rustlib/UNIT-linux/bin';self.linux_bin.mkdir(parents=True)
        for name in ('llvm-cov','llvm-profdata'):
            path=self.linux_bin/name;path.write_text('UNIT independently installed Linux executable '+name);path.chmod(0o755)
        f.unit_tool_prefixes=[str(f.physical/'tools'),str(self.linux_bin)]


    def subprocess(self,argv,**kwargs):
        if argv==['rustc','-vV']:
            from plan import COMPILER
            text='host: UNIT-linux\n'+''.join(label+': '+COMPILER[key]+'\n' for label,key in [('release','release'),('commit-hash','commit'),('LLVM version','llvm')])
            return subprocess.CompletedProcess(argv,0,text,'')
        if argv==['rustc','--print','sysroot']:return subprocess.CompletedProcess(argv,0,str(self.sysroot)+'\n','')
        if str(argv[0]).startswith(str(self.linux_bin)) and argv[1:]==['--version']:
            text='UNIT LLVM 23.1.5-rust-1.100.1-stable\nDefault target: UNIT-linux\n'
            stream=kwargs.get('stdout')
            if hasattr(stream,'write'):stream.write(text.encode());return subprocess.CompletedProcess(argv,0)
            return subprocess.CompletedProcess(argv,0,text,'')
        if argv[0]=='/usr/bin/git':return self.git.run(argv,**kwargs)
        if argv[0]=='git':
            if argv[1]=='ls-files' and Path(kwargs['cwd'])!=self.f.workspace:
                raise AssertionError('git ls-files requires the source checkout')
            if argv[1:]==['rev-parse','HEAD']:out=self.git.head+'\n'
            elif argv[1:]==['ls-files','--deleted','-z']:
                missing=[name for name in sorted(self.f.snapshot) if not (self.f.workspace/name).exists()]
                out=''.join(name+'\0' for name in missing)
            elif argv[1:]==['ls-files','--cached','--others','--exclude-standard','-z']:out='\0'.join(sorted(self.f.snapshot))+'\0'
            else:raise AssertionError('unexpected UNIT basic Git command')
            return subprocess.CompletedProcess(argv,0,out if kwargs.get('text') else out.encode(),b'')
        return self.f.unit_llvm(argv,**kwargs)


class PrimaryFixture:
    def __init__(self):
        self.context={'schema':'coverage-chain-context-v1','repository':REPOSITORY,'repository_id':123,'source_head':'b'*40,
            'workflow_sha':'a'*40,'workflow_ref':REPOSITORY+'/.github/workflows/ci.yml@refs/pull/7/merge','event_sha':'a'*40,
            'run_head_sha':'b'*40,'event':'pull_request','pr':7,'run_id':456,'run_attempt':2}
        self.calls=[];self.data={PREFIX:{'id':123,'full_name':REPOSITORY,'fork':False},
            PREFIX+'/pulls/7':{'head':{'sha':'b'*40,'repo':{'id':123,'full_name':REPOSITORY}},'base':{'repo':{'id':123}}},
            PREFIX+'/git/commits/'+'a'*40:{'sha':'a'*40,'parents':[{'sha':'b'*40}]}}
        c=self.context
        self.data[PREFIX+'/actions/runs/456']={'id':456,'repository':{'id':123,'full_name':REPOSITORY},'head_repository':{'id':123},
            'path':'.github/workflows/ci.yml','event':'pull_request','run_attempt':2,'head_sha':'b'*40,
            'pull_requests':[{'number':7,'head':{'sha':'b'*40,'repo':{'id':123}}}]}
        self.jobs=[];self.artifacts=[]
        def stamp(second):return '2026-11-20T00:00:'+str(second).zfill(2)+'Z'
        for index,name in enumerate((*REQUIRED,'coverage')):
            steps=[]
            if name in STEPS:
                steps=[{'name':STEPS[name],'number':1,'status':'completed','conclusion':'success','started_at':stamp(1),'completed_at':stamp(2)},
                    {'name':'Publish coverage aggregate bundle' if name=='coverage' else UPLOAD,'number':2,'status':'completed','conclusion':'success','started_at':stamp(3),'completed_at':stamp(8)}]
            self.jobs.append({'id':index+1,'name':name,'run_id':456,'head_sha':'b'*40,'status':'completed','conclusion':'success','started_at':stamp(0),'completed_at':stamp(9),'steps':steps})
            if name not in STEPS:continue
            row={'id':100+index,'name':name+'-'+'b'*40+'-run-456-attempt-2','expired':False,'digest':'sha256:'+'d'*64,'size_in_bytes':123,
                'workflow_run':{'id':456,'repository_id':123,'head_repository_id':123,'head_sha':'b'*40},'created_at':stamp(4),'updated_at':stamp(7)}
            self.artifacts.append(row);self.data[PREFIX+'/actions/artifacts/'+str(row['id'])]=row

    def get(self,path):self.calls.append(path);return deepcopy(self.data[path])
    def jobs_page(self,path,page):
        self.calls.append(path);assert path==PREFIX+'/actions/runs/456/attempts/'+str(self.context['run_attempt'])+'/jobs'
        return {'total_count':len(self.jobs),'jobs':deepcopy(self.jobs) if page==1 else []}
    def page(self,path,page):
        assert path==PREFIX+'/actions/runs/456/artifacts';return {'total_count':len(self.artifacts),'artifacts':deepcopy(self.artifacts) if page==1 else []}

    def get(self,endpoint):
        self.calls.append(endpoint)
        if '/actions/artifacts/' in endpoint:return deepcopy(next(row for row in self.artifacts if row['id']==int(endpoint.rsplit('/',1)[1])))
        return deepcopy(self.data[endpoint])

    def jobs_page(self,endpoint,page):
        self.calls.append(endpoint)
        expected=PREFIX+'/actions/runs/456/attempts/'+str(self.context['run_attempt'])+'/jobs'
        return {'total_count':len(self.jobs) if endpoint==expected else 0,'jobs':deepcopy(self.jobs) if page==1 and endpoint==expected else []}
