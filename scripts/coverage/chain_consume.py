"""Outer read-only consumer: fresh CI M and H reviews, never local fallback."""
import hashlib
import json
import os
import time
from pathlib import Path
from common import require,snapshot,source_modes,head,checked_json,artifact
from chain_context import PREFIX,WORKFLOW,exact_sha,completed_job
from chain_artifacts import discover,fetch_data,materialize_data,unchanged
from execution_authority import GitAuthority,CodeAuthority
from reviewed_anchor import load_anchor
from artifacts import check_sources
from source_scope import workspace_sources
from required_policy import required_scope
from measurement_v2 import complete_mac
from plan import validate
from coverage_data import strict_gate
from io_paths import IdentityIO
from safe_bundle import unique_json


def pages(client,endpoint,key):
    rows=[];total=None;finished=False
    for number in range(1,101):
        value=client.page(endpoint,number)
        if isinstance(value,list):part=value
        else:
            count=value['total_count'];require(type(count) is int and 0<=count<=10000 and (total is None or total==count),'primary pagination changed')
            total=count;part=value[key]
        require(isinstance(part,list) and len(part)<=100,'primary page differs');rows+=part
        if total is not None and len(rows)==total:finished=True;break
        if len(part)<100:finished=True;break
    require(finished and (total is None or len(rows)==total),'primary pages incomplete')
    require(len({row['id'] for row in rows})==len(rows),'duplicate primary records');return rows


def source_event(mode):
    ref=os.environ.get('GITHUB_REF','')
    return 'push' if mode=='release' or ref in {'refs/heads/main','refs/heads/master'} or ref.startswith('refs/tags/') else 'pull_request'


def wait_for_ci(client,source_head,mode):
    # 公開検査はCIと同時に起動する。成果物を探す前に同じコミットの最新実行を待つ。
    event=source_event(mode)
    deadline=time.monotonic()+90*60
    while True:
        rows=client.workflow_runs(source_head,event,1)['workflow_runs']
        matches=[row for row in rows if row['event']==event and row['path']==WORKFLOW and row['head_sha']==source_head]
        if matches:
            latest=max(matches,key=lambda row:row['run_number'])
            if latest['status']=='completed':
                require(latest['conclusion']=='success','latest source CI did not pass')
                return latest['id'],latest['run_attempt']
        require(time.monotonic()<deadline,'timed out waiting for source CI')
        time.sleep(30)


def choose_run(client,source_head,mode):
    require(mode in {'release','preflight'},'unknown external consumer mode')
    repo=client.get(PREFIX);require(repo['full_name']==PREFIX.removeprefix('/repos/') and repo['fork'] is False,'consumer repository differs')
    event=source_event(mode)
    rows=[];total=None
    for page in range(1,101):
        value=client.workflow_runs(source_head,event,page);count=value['total_count']
        require(type(count) is int and 0<=count<=10000 and (total is None or total==count),'source CI run pagination changed')
        total=count;rows+=value['workflow_runs'];require(len(rows)<=total,'extra source CI runs')
        if len(rows)==total:break
        require(value['workflow_runs'],'source CI page missing')
    require(len(rows)==total and len({r['id'] for r in rows})==total,'source CI runs missing/duplicate')
    candidates=[row for row in rows if row['event']==event and row['path']==WORKFLOW and
        (row['head_sha']==source_head or (mode=='preflight' and any(p['head']['sha']==source_head for p in row['pull_requests'])))]
    require(candidates,'fresh source CI missing; rerun existing consumer after CI completes')
    run=max(candidates,key=lambda row:row['run_number']);run=client.get(PREFIX+'/actions/runs/'+str(run['id']))
    require(run['repository']['id']==run['head_repository']['id']==repo['id'] and run['repository']['full_name']==repo['full_name']
        and run['path']==WORKFLOW and run['event']==event and (run['head_sha']==source_head or
        (mode=='preflight' and any(p['head']['sha']==source_head for p in run['pull_requests']))),'selected source CI differs')
    if mode=='release':require(run['status']=='completed' and run['conclusion']=='success' and run['head_branch'] in {'main','master'},'whole merged-source CI is not successful')
    return run,repo


def release_relationship(client,source,run,repo):
    merge=head(source);prs=pages(client,PREFIX+'/commits/'+merge+'/pulls','pull_requests')
    matches=[pr for pr in prs if pr['merged_at'] and pr['merge_commit_sha']==merge and pr['base']['ref'] in {'main','master'}
        and pr['head']['repo']['id']==pr['base']['repo']['id']==repo['id'] and pr['head']['ref'].startswith('release/v')]
    require(len(matches)==1,'merged release PR association absent/ambiguous')
    pr=client.get(PREFIX+'/pulls/'+str(matches[0]['number']));require(pr['merged'] is True and pr['merge_commit_sha']==merge and pr['draft'] is False
        and pr['number']==matches[0]['number'] and pr['head']['sha']==matches[0]['head']['sha']
        and pr['head']['repo']['id']==pr['base']['repo']['id']==repo['id']
        and pr['head']['ref'].startswith('release/v') and pr['base']['ref'] in {'main','master'},'release PR is not merged/ready/same-repository')
    reviewed=exact_sha(pr['head']['sha']);authority=GitAuthority(source,merge)
    m=authority.objects([merge],'commit')[merge];h=authority.objects([reviewed],'commit')[reviewed]
    require(m.splitlines()[0]==h.splitlines()[0] and b'parent '+reviewed.encode() in m.splitlines(),'merge M tree/parents do not bind reviewed H')
    from cloud_reviews import completed
    reviews=completed(client,pr['number'],reviewed)
    authority.verify();return {'pr':pr['number'],'reviewed_head':reviewed,'merge_head':merge,'cloud_reviews':reviews}



def verify_result(restored,context,source,code_root,output):
    rows=[row for name,row in restored['files'].items() if Path(name).name=='chain-summary.json']
    require(len(rows)==1,'final aggregate summary missing/ambiguous')
    summary=unique_json(Path(rows[0]['physical']).read_bytes())
    require(set(summary)=={'schema','context','canonical_roots','workspace','source_snapshot','source_modes','plan','result','inputs'}
        and summary['schema']=='coverage-chain-summary-v1' and summary['context']==context,'aggregate summary context differs')
    io,_,_=materialize_data({'coverage':restored},summary['canonical_roots'],output/'materialized',source)
    plan=checked_json(summary['plan'],io=io);anchor=load_anchor(plan['anchor'],plan['anchor']['sha256'],io=io)
    require(plan['source_snapshot']==summary['source_snapshot'],'aggregate source identity differs')
    hashes=check_sources(plan,anchor['expected']['source_count'],io=io);modes=checked_json(summary['source_modes'],io=io)
    require(snapshot(source)==hashes and source_modes(source,hashes)==modes,'consumer actual S differs from measured M/H')
    authority=GitAuthority(source,context['source_head']);authority.bind(hashes,modes)
    code=CodeAuthority(code_root,hashes,modes)
    from cohort_origin import create_origin
    require(head(code_root)==os.environ['GITHUB_WORKFLOW_SHA'],'consumer executing T differs from its actual workflow')
    # 復元先は Git 管理外。記録のパスだけを解決し、Git の検査には実際の checkout を渡す。
    record=dict(summary['source_snapshot'])
    record['path']=str(io.physical(Path(record['path'])))
    require(source_modes(Path(summary['workspace']),hashes,io=io)==modes,'restored source modes differ')
    create_origin(code_root,source,record,{'workflow_sha':head(code_root)},io=IdentityIO())
    scope=workspace_sources(plan,hashes,anchor['workspace_manifests'],io=io);required_scope(plan,hashes,scope)
    complete_mac(anchor,io=io);validate(plan,plan['anchor']['sha256'],io=io)
    result=checked_json(summary['result'],io=io);official=strict_gate(checked_json(result['official_json'],io=io))
    collector=checked_json(result['collector_result'],io=io)
    require(result['cohort_context']==context and result['source_snapshot']==plan['source_snapshot']
        and result['official_json']==collector['official_json'] and result['exit']==collector['exit']==0
        and official['admission'] is True and all(result[key]==collector[key]==value for key,value in official.items()),'official common JSON is not exact 100/0')
    code.verify();authority.verify();authority.bind(hashes,modes);io.verify_pin()
    return summary,result


def consume(client,source,code_root,mode,output):
    require(os.environ.get('GITHUB_ACTIONS')=='true','external consumer requires Actions; no local fallback')
    source=Path(source);candidate=head(source)
    completed=wait_for_ci(client,candidate,mode)
    run,repo=choose_run(client,candidate,mode)
    require((run['id'],run['run_attempt'])==completed and run['status']=='completed'
            and run['conclusion']=='success','source CI changed after completion')
    hashes=snapshot(source);modes=source_modes(source,hashes)
    source_git=GitAuthority(source,candidate);source_binding=source_git.bind(hashes,modes)
    code_git=GitAuthority(code_root,head(code_root))
    source_sha=hashlib.sha256((json.dumps(hashes,ensure_ascii=False,indent=2)+'\n').encode()).hexdigest()
    provisional={'repository':repo['full_name'],'repository_id':repo['id'],'source_head':candidate,
        'run_head_sha':run['head_sha'],'run_id':run['id'],'run_attempt':run['run_attempt']}
    binding=discover(client,provisional,'coverage',source_sha)
    restored=fetch_data(client,binding,output/'download',source)
    rows=[row for name,row in restored['files'].items() if Path(name).name=='chain-summary.json']
    require(len(rows)==1,'final aggregate summary missing/ambiguous')
    summary=unique_json(Path(rows[0]['physical']).read_bytes());context=summary['context']
    fields={'schema','repository','repository_id','source_head','workflow_sha','workflow_ref','event_sha','run_head_sha','event','pr','run_id','run_attempt'}
    require(set(context)==fields and context['schema']=='coverage-chain-context-v1'
        and all(context[key]==value for key,value in provisional.items()) and context['event']==run['event'],'delivered CI context differs from primary run')
    workflow=exact_sha(context['workflow_sha']);require(context['event_sha']==workflow,'workflow/event code identity differs')
    if run['event']=='push':
        require(workflow==candidate and context['pr'] is None and context['workflow_ref']==repo['full_name']+'/'+WORKFLOW+'@refs/heads/'+run['head_branch'],'fresh merged M workflow differs')
    else:
        pr=client.get(PREFIX+'/pulls/'+str(context['pr']));commit=client.get(PREFIX+'/git/commits/'+workflow)
        require(pr['head']['sha']==candidate and pr['head']['repo']['id']==pr['base']['repo']['id']==repo['id']
            and commit['sha']==workflow and (workflow==candidate or candidate in [row['sha'] for row in commit['parents']])
            and context['workflow_ref']==repo['full_name']+'/'+WORKFLOW+'@refs/pull/'+str(context['pr'])+'/merge','PR H/workflow T association differs')
    summary,result=verify_result(restored,context,source,code_root,output)
    from restore_review import merged_files
    final_files=merged_files({'coverage':restored},source)
    for phase,role in [('mac','mac-workspace-all-features'),('native','native')]:
        producer=discover(client,context,role,source_sha,summary['inputs'][phase])
        require(producer['artifact']['created_at']<=binding['artifact']['created_at'],'producer artifact created after aggregate')
        delivered=fetch_data(client,producer,output/phase,source)
        inputs=merged_files({phase:delivered},source)
        require(set(inputs)<=set(final_files) and all(all(inputs[name][key]==final_files[name][key] for key in ('sha256','mode','size')) for name in inputs),'final aggregate lost/changed producer closure')
        unchanged(client,context,role,producer)
    relation=release_relationship(client,source,run,repo) if mode=='release' else None
    unchanged(client,context,'coverage',binding)
    require(client.get(PREFIX+'/actions/runs/'+str(run['id']))==run,'CI run changed during external consumption')
    require(source_git.bind(hashes,modes)==source_binding,'consumer actual committed source changed')
    code_git.verify();CodeAuthority(code_root,hashes,modes).verify()
    require(head(code_root)==os.environ['GITHUB_WORKFLOW_SHA'],'consumer workflow T HEAD changed')
    return {'schema':'coverage-external-consumer-v1','mode':mode,'source_head':candidate,'ci_run':run['id'],
        'run_attempt':run['run_attempt'],'official_result':summary['result'],'merged_review':relation,'exit':0}
