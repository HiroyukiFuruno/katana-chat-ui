"""One CI run has separate measured S, workflow T and primary run-head identities."""
import os
from pathlib import Path
import re
from common import require,head
from github_binding import GitHubReadClient,REPOSITORY,positive_id,digest
from safe_bundle import unique_json
from execution_authority import GitAuthority

PREFIX='/repos/'+REPOSITORY
WORKFLOW='.github/workflows/ci.yml'
PRODUCERS=('mac-workspace-all-features','native')
NONCOVERAGE=('lint','ast-lint','test','ui-harness','native-ui-matrix')
REQUIRED=(*NONCOVERAGE,*PRODUCERS)
UPLOAD='Publish coverage producer bundle'
STEPS={'mac-workspace-all-features':'Complete Mac measurement','native':'Complete native four-role measurement','coverage':'Official common coverage'}


class ChainClient(GitHubReadClient):
    def workflow_runs(self,source_head,event,page):
        exact_sha(source_head)
        require(event in {'push','pull_request'} and type(page) is int and 1<=page<=100,'invalid CI run query')
        return self._request(PREFIX+'/actions/workflows/ci.yml/runs?head_sha='+source_head+'&event='+event+'&per_page=100&page='+str(page))

    def page(self,endpoint,page):
        allowed=(r'/actions/runs/[1-9][0-9]*/artifacts',r'/pulls/[1-9][0-9]*/reviews',r'/issues/[1-9][0-9]*/comments',r'/commits/[0-9a-f]{40,64}/pulls',r'/actions/workflows/ci\.yml/runs')
        suffix=endpoint.removeprefix(PREFIX)
        require(endpoint.startswith(PREFIX) and any(re.fullmatch(pattern,suffix) for pattern in allowed)
            and type(page) is int and 1<=page<=100,'unknown primary pagination endpoint')
        return self._request(endpoint+'?per_page=100&page='+str(page))


def exact_sha(value):
    require(isinstance(value,str) and re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}',value),'exact commit SHA required');return value


def runtime(client,source_root,code_root,role):
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REPOSITORY')==REPOSITORY
        and os.environ.get('GITHUB_JOB')==role and role in {*PRODUCERS,'coverage'},'actual common-chain job context absent')
    event=os.environ['GITHUB_EVENT_NAME'];require(event in {'pull_request','push'},'common chain uses existing PR/push only')
    payload_path=Path(os.environ['GITHUB_EVENT_PATH']);require(payload_path.is_file() and payload_path.stat().st_size<=16*1024*1024,'event data missing/large')
    payload=unique_json(payload_path.read_bytes());repo=client.get(PREFIX)
    require(repo['full_name']==REPOSITORY and repo['fork'] is False,'pipeline repository differs')
    rid=positive_id(repo['id']);source=exact_sha(head(source_root));code=exact_sha(head(code_root))
    require(code==exact_sha(os.environ['GITHUB_WORKFLOW_SHA'])
        and os.environ['GITHUB_WORKFLOW_REF'].startswith(REPOSITORY+'/'+WORKFLOW+'@'),'actual workflow T origin differs')
    number=None
    if event=='pull_request':
        number=positive_id(payload['number']);pr=client.get(PREFIX+'/pulls/'+str(number))
        require(pr['head']['repo']['id']==pr['base']['repo']['id']==rid and pr['head']['repo']['full_name']==REPOSITORY
            and pr['head']['sha']==payload['pull_request']['head']['sha']==source,'source S is not exact same-repo PR H')
        require(os.environ['GITHUB_SHA']==code,'PR event merge identity differs from workflow T')
        commit=client.get(PREFIX+'/git/commits/'+code)
        require(commit['sha']==code and (code==source or source in [row['sha'] for row in commit['parents']]),'workflow merge T is not based on measured H')
    else:
        require(os.environ['GITHUB_REF'] in {'refs/heads/main','refs/heads/master'} and os.environ['GITHUB_SHA']==source==code,
            'fresh merged-source chain is not the exact target-branch M')
    run_id=positive_id(int(os.environ['GITHUB_RUN_ID']));attempt=positive_id(int(os.environ['GITHUB_RUN_ATTEMPT']))
    run=client.get(PREFIX+'/actions/runs/'+str(run_id))
    require(run['id']==run_id and run['repository']['id']==rid and run['repository']['full_name']==REPOSITORY
        and run['head_repository']['id']==rid and run['path']==WORKFLOW and run['event']==event
        and run['run_attempt']==attempt,'primary run/repository/workflow/attempt differs')
    require(run['head_sha'] in ({source,code} if event=='pull_request' else {source}),'primary run head differs')
    if number is not None and run['pull_requests']:
        require(any(p['number']==number and p['head']['sha']==source and p['head']['repo']['id']==rid for p in run['pull_requests']),'run association contradicts explicit event PR H')
    return {'schema':'coverage-chain-context-v1','repository':REPOSITORY,'repository_id':rid,'source_head':source,
        'workflow_sha':code,'workflow_ref':os.environ['GITHUB_WORKFLOW_REF'],'event_sha':os.environ['GITHUB_SHA'],
        'run_head_sha':run['head_sha'],'event':event,'pr':number,'run_id':run_id,'run_attempt':attempt}


def coherent(left,right):
    require(left==right,'source/workflow/run/attempt cohort differs')


def needs_file(path):
    path=Path(path);require(path.is_file() and path.stat().st_size<=1024*1024,'required needs data absent/large')
    value=unique_json(path.read_bytes());require(set(value)==set(REQUIRED),'missing/extra required predecessor')
    require(all(row['result']=='success' for row in value.values()),'failed/skipped/cancelled/pending predecessor')
    return value


def attempt_jobs(client,context):
    endpoint=PREFIX+'/actions/runs/'+str(context['run_id'])+'/attempts/'+str(context['run_attempt'])+'/jobs'
    jobs=[];total=None
    for page in range(1,101):
        result=client.jobs_page(endpoint,page);count=result['total_count']
        require(type(count) is int and 0<count<=10000 and (total is None or total==count),'attempt job pagination changed')
        total=count;require(isinstance(result['jobs'],list) and len(result['jobs'])<=100,'invalid job page')
        jobs+=result['jobs'];require(len(jobs)<=total,'extra attempt jobs')
        if len(jobs)==total:break
        require(result['jobs'],'attempt jobs page missing')
    require(len(jobs)==total and len({positive_id(j['id']) for j in jobs})==len(jobs),'duplicate/missing exact attempt jobs')
    return jobs


def completed_job(client,context,name,*,all_prerequisites=False):
    jobs=attempt_jobs(client,context)
    for required in (REQUIRED if all_prerequisites else (name,)):
        rows=[job for job in jobs if job['name']==required]
        require(len(rows)==1 and rows[0]['run_id']==context['run_id'] and rows[0]['head_sha']==context['run_head_sha']
            and rows[0]['status']=='completed' and rows[0]['conclusion']=='success','required producer/check not successful in this attempt: '+required)
    selected=next(job for job in jobs if job['name']==name)
    require(all(step['status']=='completed' and step['conclusion'] in {'success','skipped'} for step in selected['steps']),
        'a failed producer step was hidden by job success')
    return selected


def producer_attempt(client, context, role, job):
    """GitHub が部分再実行で引き継いだ成功ジョブの実行元を照合する。"""
    from attempt_binding import instant
    attempt = positive_id(context['run_attempt'])
    if role not in PRODUCERS or attempt == 1 or 'created_at' not in job:
        return attempt
    fields = ('run_id', 'head_sha', 'name', 'runner_id', 'started_at', 'completed_at', 'steps')
    # 引き継ぎ時はジョブIDが変わるが実行時刻とステップは複製される。
    while instant(job['created_at']) > instant(job['completed_at']):
        require(attempt > 1 and job['run_attempt'] == attempt and job['name'] == role and job['status'] == 'completed'
                and job['conclusion'] == 'success', 'invalid carried producer')
        positive_id(job['runner_id'])
        attempt -= 1
        prior = completed_job(client, dict(context, run_attempt=attempt), role)
        require(prior['run_attempt'] == attempt and job['id'] != prior['id'] and all(job[key] == prior[key] for key in fields)
                and 'created_at' in prior, 'carried producer differs from the original job')
        job = prior
    require(instant(job['created_at']) <= instant(job['started_at']), 'ambiguous producer chronology')
    return attempt
