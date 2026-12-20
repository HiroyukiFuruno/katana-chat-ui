"""Pre-native Root anchor/source handoff, independent of final native success."""
import hashlib
import json
from pathlib import Path
import re
from common import require,sha256,LOCKS,MEMBERS
from github_binding import API,REPOSITORY,PR_URL,positive_id,digest,verify_producer,WORKFLOW
from attempt_binding import verify_attempt
from root_documents import read_blob
from safe_bundle import LIMITS,CONTEXT_FIELDS,restore_bundle,unique_json,verify_staging
from directory_io import fresh_directory,existing_directory
from transport_fetch import download_archive
from restore_review import merged_files
from prefix_materialize import assigned,validate_roots,_tree,_copy_record
from io_paths import canonical_path,safe_components,CanonicalIO,load_io
from safe_output import fresh_output
from artifacts import check_sources,checked_json,artifact
from reviewed_anchor import load_anchor
from source_scope import workspace_sources
from execution_authority import GitAuthority,CodeAuthority

MARKER='KCU-COVERAGE-NATIVE-BOOTSTRAP-V1\n'
BOOT_FIELDS={'schema','repository','pr','candidate_head','pins','documents','mac_producer','canonical_roots','canonical_workspace','canonical_cargo'}
PRODUCER_FIELDS={'producer','repository','run_id','run_attempt','job_id','artifact_id','archive_sha256','bundle_manifest_sha256','upload_step_number'}


def verify_bootstrap(client,comment_id,head):
    prefix='/repos/'+REPOSITORY;repo=client.get(prefix)
    require(repo['full_name']==REPOSITORY and repo['fork'] is False,'bootstrap repository differs')
    comment=client.get(prefix+'/issues/comments/'+str(positive_id(comment_id)))
    require(comment['id']==comment_id and comment['user']['id']==repo['owner']['id'],'bootstrap publisher differs from existing Root')
    require(comment['body'].startswith(MARKER),'pre-native Root bootstrap marker absent')
    payload=unique_json(comment['body'][len(MARKER):].encode())
    binding=validate_bootstrap_payload(client,payload,head,repo)
    require(comment['issue_url']==API+prefix+'/issues/'+str(binding['pr']),'bootstrap comment is on a different PR')
    return dict(binding,comment_id=comment_id,comment_body_sha256=hashlib.sha256(comment['body'].encode()).hexdigest())


def validate_bootstrap_payload(client,payload,head,repo):
    prefix='/repos/'+REPOSITORY
    require(set(payload)==BOOT_FIELDS and payload['schema'] in {'root-native-bootstrap-v1','root-native-bootstrap-v2'}
            and payload['repository']==REPOSITORY and payload['candidate_head']==head,'bootstrap schema/repo/head differs')
    require(re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}',head),'bootstrap exact candidate required')
    pr_id=positive_id(payload['pr']);pr=client.get(prefix+'/pulls/'+str(pr_id))
    require(pr['number']==pr_id
            and pr['html_url']==PR_URL+str(pr_id) and pr['head']['sha']==head
            and pr['head']['repo']['id']==repo['id'] and pr['head']['repo']['full_name']==REPOSITORY
            and pr['base']['repo']['id']==repo['id'],'bootstrap is not same-repo candidate PR')
    pins=payload['pins'];require(set(pins)=={'anchor','source_snapshot'},'pre-native anchor/source external pins required')
    for value in pins.values():digest(value)
    docs=payload['documents'];require(set(docs)=={'anchor','source_snapshot','anchor_review'},'bootstrap three documents required')
    paths=set()
    for name,record in docs.items():
        require(set(record)=={'path','sha256','size','blob_oid'},'bootstrap document record differs')
        path=str(canonical_path(record['path']));require(path.casefold() not in paths,'bootstrap document alias');paths.add(path.casefold())
        digest(record['sha256']);require(type(record['size']) is int and 0<record['size']<=LIMITS.manifest
            and re.fullmatch('[0-9a-f]{40}',record['blob_oid']),'bootstrap document OID/size differs')
        if name in pins:require(record['sha256']==pins[name],'bootstrap external document pin differs')
    validate_roots(payload['canonical_roots']);workspace=str(canonical_path(payload['canonical_workspace']))
    require(workspace in payload['canonical_roots'],'bootstrap workspace needs its own exact root')
    cargo=str(canonical_path(payload['canonical_cargo']));require(cargo!=workspace,'bootstrap cargo/workspace identity differs')
    mac=payload['mac_producer'];require(set(mac)==PRODUCER_FIELDS and mac['producer']=='mac-workspace-all-features'
        and mac['repository']==REPOSITORY,'bootstrap requires the successful Mac producer only')
    measurement=payload['schema']=='root-native-bootstrap-v2'
    primary=verify_producer(client,prefix,repo['id'],pr,head,mac,'root-coverage-transport-v6' if measurement else 'root-coverage-transport-v3')
    from attempt_binding import verify_mac_measurement_attempt
    context=(verify_mac_measurement_attempt if measurement else verify_attempt)(client,prefix,head,mac,primary);context['source_snapshot_sha256']=pins['source_snapshot']
    return {'schema':'github-native-bootstrap-v2' if measurement else 'github-native-bootstrap-v1','repository':REPOSITORY,
        'candidate_head':head,'pr':pr_id,'pins':dict(pins),'documents':docs,'mac_producer':context,
        'mac_producer_record':dict(mac),'canonical_roots':payload['canonical_roots'],'canonical_workspace':workspace,'canonical_cargo':cargo,
        'formal_admission':False}


def stage_bootstrap(client,comment_id,head,output,workspace):
    binding=verify_bootstrap(client,comment_id,head)
    out=fresh_output(output,[workspace/'tmp/coverage-required/native-bootstrap'],[workspace/'scripts',workspace/'.git'])
    mac=binding['mac_producer'];require(0<mac['archive_size']<=LIMITS.archive,'bootstrap archive size limit')
    with fresh_directory(workspace,out) as directory:
        archive=out/'mac.zip'
        download_archive(client,mac['artifact_id'],archive,mac['archive_sha256'],expected_size=mac['archive_size'],directory=directory)
        require(archive.stat().st_size==mac['archive_size'] and sha256(archive)==mac['archive_sha256'],'bootstrap archive identity differs')
        bundle=restore_bundle(archive,mac['archive_sha256'],mac['bundle_manifest_sha256'],
            {key:mac[key] for key in CONTEXT_FIELDS},out/'mac',out,parent_directory=directory)
        docs={}
        with directory.child('documents') as delivery:
            for index,(name,record) in enumerate(sorted(binding['documents'].items())):
                raw=read_blob(client,record);filename=str(index).zfill(8)
                with delivery.create_file(filename) as target:target.write(raw)
                docs[record['path']]={'physical':str(delivery.path/filename),'sha256':record['sha256'],'size':len(raw),'mode':'100644'}
        restored={'mac-workspace-all-features':bundle,'bootstrap-documents':{'files':docs}}
        merged_files(restored,out)
        require(verify_bootstrap(client,comment_id,head)==binding,'pre-native Root pins changed during staging')
        for name,value in [('bootstrap.json',binding),('restored.json',restored)]:directory.write_json(name,value)
        return binding,restored


def verify_bootstrap_staging(client,binding,restored,staging):
    require(verify_bootstrap(client,binding['comment_id'],binding['candidate_head'])==binding,'pre-native Root pins changed')
    mac=binding['mac_producer'];archive=safe_components(staging/'mac.zip')
    require(sha256(archive)==mac['archive_sha256'] and archive.stat().st_size==mac['archive_size'],'bootstrap archive changed')
    bundle=verify_staging(staging/'mac',mac['bundle_manifest_sha256'],{key:mac[key] for key in CONTEXT_FIELDS},mac['archive_sha256'])
    require(bundle==restored['mac-workspace-all-features'],'bootstrap mutable index differs')
    docs=restored['bootstrap-documents']['files']
    require(set(docs)=={r['path'] for r in binding['documents'].values()},'bootstrap document closure differs')
    for record in binding['documents'].values():
        current=docs[record['path']];physical=safe_components(canonical_path(current['physical']))
        require(physical.is_relative_to(staging/'documents') and current['sha256']==record['sha256']
                and current['size']==record['size'] and current['mode']=='100644'
                and sha256(physical)==record['sha256'],'bootstrap document changed')
    return merged_files(restored,staging)


def _install_workspace(directory,records,snapshot,*,check_prefix=True):
    leaves={};groups={}
    for name,record in records.items():
        if name in snapshot:continue
        if check_prefix:require(name.startswith('tmp/coverage-required/'),'bootstrap extra workspace file outside ignored evidence')
        first,*tail=name.split('/')
        if tail:groups.setdefault(first,{})['/'.join(tail)]=record
        else:leaves[first]=record
    for name,record in leaves.items():_copy_record(directory,name,record)
    for name,children in groups.items():
        with directory.child(name,fresh=False) as child:_install_workspace(child,children,{},check_prefix=False)


def install_bootstrap(client,binding,restored,staging,workspace,external_output,runner_temp,git_authority,*,trusted_root=None):
    staging=canonical_path(staging);workspace=canonical_path(workspace);runner_temp=canonical_path(runner_temp)
    files=verify_bootstrap_staging(client,binding,restored,staging)
    source=binding['documents']['source_snapshot'];snapshot=unique_json(Path(files[source['path']]['physical']).read_bytes())
    require(isinstance(snapshot,dict) and {name for name in snapshot if name.endswith('Cargo.lock')}==LOCKS,'bootstrap seven locks required')
    groups=assigned(files,binding['canonical_roots']);logical_workspace=binding['canonical_workspace']
    workspace_records=groups.pop(logical_workspace)
    require(set(snapshot)<=set(workspace_records),'bootstrap omitted candidate source')
    modes={name:workspace_records[name]['mode'] for name in snapshot}
    require(all(workspace_records[name]['sha256']==snapshot[name] for name in snapshot),'bootstrap source catalog differs')
    require(git_authority is not None and git_authority.checkout==workspace and git_authority.candidate_head==binding['candidate_head'],'bootstrap explicit candidate Git authority required')
    candidate=git_authority.bind(snapshot,modes);code=CodeAuthority(workspace if trusted_root is None else trusted_root,snapshot,modes)
    require(not workspace.is_relative_to(runner_temp) and not runner_temp.is_relative_to(workspace),'native external roots must not overlap workspace')
    out=fresh_output(external_output,[runner_temp],[workspace,staging])
    with fresh_directory(runner_temp,out) as directory:
        bindings={logical_workspace:str(workspace)}
        with directory.child('roots') as roots:
            for index,(canonical,records) in enumerate(sorted(groups.items())):
                with roots.child(str(index).zfill(8)) as physical:
                    _tree(physical,records);bindings[canonical]=str(physical.path)
        with existing_directory(workspace) as checkout:_install_workspace(checkout,workspace_records,snapshot)
        io=CanonicalIO(binding['canonical_roots'],bindings)
        for logical,record in files.items():
            actual=io.physical(logical)
            require(actual.is_file() and sha256(actual)==record['sha256'] and actual.stat().st_size==record['size']
                and ('100755' if actual.stat().st_mode&0o100 else '100644')==record['mode'],'installed bootstrap identity differs')
        anchor_record={key:binding['documents']['anchor'][key] for key in ('path','sha256')}
        anchor=load_anchor(anchor_record,binding['pins']['anchor'],io=io)
        require(anchor['workspace']==logical_workspace and anchor['source_snapshot']=={key:source[key] for key in ('path','sha256')}
                and anchor['review_evidence']=={key:binding['documents']['anchor_review'][key] for key in ('path','sha256')},'bootstrap anchor/source/review differ')
        from plan import COMPILER
        require(anchor['compiler']==COMPILER,'pre-native compiler differs from the fixed cohort')
        capture=checked_json(anchor['baseline']['capture'],io=io)
        require('run' in capture,'native bootstrap requires the fresh Mac capture run')
        mac_run=checked_json(capture['run'],io=io)
        require(mac_run.get('canonical_cargo')==binding['canonical_cargo'],'pre-native canonical Cargo identity differs from fresh Mac capture')
        if binding['schema']=='github-native-bootstrap-v2':
            from mac_measurement import verify_complete_mac
            verify_complete_mac(anchor,binding['mac_producer'],io=io)
        checked=check_sources(anchor,anchor['expected']['source_count'],io=io)
        scope=workspace_sources(anchor,checked,anchor['workspace_manifests'],io=io)
        require(set(scope['members'])=={str(Path(logical_workspace)/member) for member in MEMBERS},'bootstrap all seven members required')
        code.verify();git_authority.verify()
        require(verify_bootstrap_staging(client,binding,restored,staging)==files,'bootstrap pins changed during installation')
        document={'schema':'coverage-canonical-io-v1','canonical_roots':binding['canonical_roots'],'bindings':bindings}
        directory.write_json('bindings.json',document)
        result={'schema':'coverage-native-bootstrap-ready-v1','binding':binding,'candidate':candidate,
            'source_modes':modes,'io_bindings':str(out/'bindings.json'),'io_bindings_sha256':sha256(out/'bindings.json'),
            'reviewed_anchor':anchor_record,'source_snapshot':{key:source[key] for key in ('path','sha256')},'formal_admission':False}
        directory.write_json('ready.json',result);return result
