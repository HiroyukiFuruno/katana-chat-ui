"""Primary attempt/job/upload correlation; live GitHub acceptance remains unverified."""
from datetime import datetime, timezone
from common import require

UPLOAD_STEP = "Publish coverage producer bundle"
MAX_JOB_PAGES = 100


def instant(value):
    require(isinstance(value, str), "primary timestamp absent")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(result.tzinfo is not None and result.utcoffset() == timezone.utc.utcoffset(result),
            "primary timestamp must be UTC")
    return result


def _verify_attempt(client, prefix, head, record, artifact,*,measurement=False):
    from github_binding import positive_id, digest
    run_id, attempt = positive_id(record['run_id']), positive_id(record['run_attempt'])
    job_id = positive_id(record['job_id'])
    number = positive_id(record['upload_step_number'])
    jobs, total = [], None
    for page in range(1, MAX_JOB_PAGES + 1):
        endpoint = prefix + '/actions/runs/' + str(run_id) + '/attempts/' + str(attempt) + '/jobs'
        result = client.jobs_page(endpoint, page)
        require(type(result['total_count']) is int and 0 < result['total_count'] <= 10000, 'invalid attempt job total')
        require(total is None or total == result['total_count'], 'attempt pagination changed')
        total = result['total_count']
        require(isinstance(result['jobs'], list) and len(result['jobs']) <= 100, 'invalid attempt job page')
        jobs += result['jobs']
        require(len(jobs) <= total, 'extra attempt jobs')
        if len(jobs) == total:
            break
        require(result['jobs'], 'missing attempt job page')
    for item in jobs:positive_id(item['id'])
    require(total == len(jobs) and len({item['id'] for item in jobs}) == len(jobs), 'missing/duplicate attempt jobs')
    selected = [item for item in jobs if item['id'] == job_id]
    require(len(selected) == 1, 'artifact job absent from exact attempt')
    job = selected[0]
    positive_id(job['run_id'])
    require(job['run_id'] == run_id and job['head_sha'] == head and job['name'] == record['producer']
            and job['status'] == 'completed' and job['conclusion'] in ({'success','failure'} if measurement else {'success'}), 'producer job differs')
    capture=None
    if measurement:
        require(record['producer']=='mac-workspace-all-features','failure classification is Mac-only')
        for other in jobs:
            if other['id']!=job_id:require(other['status']=='completed' and other['conclusion'] in {'success','skipped'},'another required job failed')
        matches=[step for step in job['steps'] if step['name']=='Fresh Mac execution and official reexport']
        require(len(matches)==1,'exact Mac capture step absent')
        capture=matches[0]
        expected='failure' if job['conclusion']=='failure' else 'success'
        require(capture['status']=='completed' and capture['conclusion']==expected,'Mac capture/job outcome differs')
        required={'Validate complete Mac measurement','Stage source-preserving producer bundle',UPLOAD_STEP}
        for name in required:
            selected=[step for step in job['steps'] if step['name']==name]
            require(len(selected)==1 and selected[0]['status']=='completed' and selected[0]['conclusion']=='success','Mac measurement validation/stage/upload not successful')
        for step in job['steps']:
            if step is not capture:require(step['status']=='completed' and step['conclusion'] in {'success','skipped'},'failure other than the exact Mac threshold capture')
    # artifact.workflow_runに存在しないattempt欄を仮定せず、attempt専用endpointのjobを使う。
    steps = [step for step in job['steps'] if step['name'] == UPLOAD_STEP]
    require(len(steps) == 1 and steps[0]['number'] == number and steps[0]['status'] == 'completed'
            and steps[0]['conclusion'] == 'success', 'exact producer upload step absent')
    step = steps[0]
    positive_id(step['number'])
    times = [instant(job['started_at']), instant(step['started_at']), instant(artifact['created_at']),
             instant(artifact['updated_at']), instant(step['completed_at']), instant(job['completed_at'])]
    require(times == sorted(times), 'artifact is outside exact attempt upload interval')
    digest(record['bundle_manifest_sha256'])
    context={'producer':record['producer'], 'repository':record['repository'], 'candidate_head':head,
            'run_id':run_id, 'run_attempt':attempt, 'job_key':record['producer'], 'job_id':job_id,
            'artifact_id':record['artifact_id'], 'archive_sha256':record['archive_sha256'],
            'archive_size':artifact['size_in_bytes'], 'bundle_manifest_sha256':record['bundle_manifest_sha256'],
            'upload_step_number':number, 'job_started_at':job['started_at'], 'job_completed_at':job['completed_at'],
            'upload_started_at':step['started_at'], 'upload_completed_at':step['completed_at'],
            'artifact_created_at':artifact['created_at'], 'artifact_updated_at':artifact['updated_at']}
    if measurement:
        validation=next(item for item in job['steps'] if item['name']=='Validate complete Mac measurement')
        stage=next(item for item in job['steps'] if item['name']=='Stage source-preserving producer bundle')
        order=[instant(job['started_at']),instant(capture['started_at']),instant(capture['completed_at']),
            instant(validation['started_at']),instant(validation['completed_at']),instant(stage['started_at']),
            instant(stage['completed_at']),instant(step['started_at'])]
        require(order==sorted(order) and capture['number']<validation['number']<stage['number']<step['number'],
                'Mac capture/measurement/upload order differs')
        context.update(expected_capture_exit=1 if job['conclusion']=='failure' else 0,
            capture_started_at=capture['started_at'],capture_completed_at=capture['completed_at'],
            measurement_content_verified=False)
    return context


def verify_attempt(client,prefix,head,record,artifact):
    return _verify_attempt(client,prefix,head,record,artifact)


def verify_mac_measurement_attempt(client,prefix,head,record,artifact):
    return _verify_attempt(client,prefix,head,record,artifact,measurement=True)
