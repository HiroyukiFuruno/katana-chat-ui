"""Bind each artifact to the execution GitHub reports for this run."""
import hashlib
from pathlib import Path
from common import require,sha256
from github_binding import positive_id,digest
from chain_context import PREFIX,STEPS,UPLOAD,completed_job,producer_attempt
from attempt_binding import instant
from safe_bundle import LIMITS,restore_bundle,verify_staging
from transport_fetch import download_archive
from directory_io import fresh_directory
from restore_review import merged_files
from prefix_materialize import assigned,_tree,verify_materialized
from io_paths import CanonicalIO,canonical_path


def metadata(client,context,role,artifact_id,archive_sha,manifest_sha,source_sha=None,*,all_prerequisites=False):
    require(role in {'mac-workspace-all-features','native','coverage'},'unknown chain artifact role')
    job=completed_job(client,context,role,all_prerequisites=all_prerequisites)
    context=dict(context,run_attempt=producer_attempt(client,context,role,job))
    step_name='Publish coverage aggregate bundle' if role=='coverage' else UPLOAD
    upload=[step for step in job['steps'] if step['name']==step_name]
    measure=[step for step in job['steps'] if step['name']==STEPS[role]]
    require(len(upload)==len(measure)==1 and upload[0]['conclusion']==measure[0]['conclusion']=='success'
        and measure[0]['number']<upload[0]['number'],'exact complete measurement/upload missing')
    artifact=client.get(PREFIX+'/actions/artifacts/'+str(positive_id(int(artifact_id))))
    name=role+'-'+context['source_head']+'-run-'+str(context['run_id'])+'-attempt-'+str(context['run_attempt'])
    require(type(artifact['id']) is int and artifact['id']==int(artifact_id) and artifact['name']==name and artifact['expired'] is False
        and artifact['digest']=='sha256:'+digest(archive_sha)
        and type(artifact['size_in_bytes']) is int and 0<artifact['size_in_bytes']<=LIMITS.archive,'artifact identity/digest/size/expiry differs')
    run=artifact['workflow_run'];require(run['id']==context['run_id'] and run['repository_id']==context['repository_id']
        and run['head_repository_id']==context['repository_id'] and run['head_sha']==context['run_head_sha'],'artifact run/source association differs')
    times=[instant(job['started_at']),instant(measure[0]['started_at']),instant(measure[0]['completed_at']),
        instant(upload[0]['started_at']),instant(artifact['created_at']),instant(artifact['updated_at']),instant(upload[0]['completed_at']),instant(job['completed_at'])]
    require(times==sorted(times),'artifact outside exact attempt measurement/upload interval')
    binding={'producer':role,'repository':context['repository'],'candidate_head':context['source_head'],
        'run_id':context['run_id'],'run_attempt':context['run_attempt'],'job_key':role,
        'source_snapshot_sha256':digest(source_sha) if source_sha is not None else None}
    if role=='coverage':binding['schema']='coverage-common-result-context-v1'
    return {'artifact':artifact,'context':binding,'manifest_sha256':digest(manifest_sha) if manifest_sha is not None else None,
        'archive_sha256':archive_sha,'job_id':job['id'],'measure_step':measure[0],'upload_step':upload[0]}


def fetch_data(client,binding,output,workspace):
    output=canonical_path(output);workspace=canonical_path(workspace)
    require(binding['context']['source_snapshot_sha256'] is not None,'source SHA must be fixed before data restore')
    with fresh_directory(workspace,output) as directory:
        archive=output/'artifact.zip';data=binding['artifact']
        download_archive(client,data['id'],archive,binding['archive_sha256'],expected_size=data['size_in_bytes'],directory=directory)
        require(archive.stat().st_size==data['size_in_bytes'] and sha256(archive)==binding['archive_sha256'],'downloaded artifact bytes differ')
        manifest_pin=binding['manifest_sha256']
        if manifest_pin is None:
            import zipfile
            from safe_bundle import preflight
            with zipfile.ZipFile(archive) as zipped:
                names=preflight(zipped,LIMITS)
                require('bundle.json' in names,'manifest absent')
                raw=zipped.read('bundle.json');require(len(raw)<=LIMITS.manifest,'manifest too large')
                manifest_pin=hashlib.sha256(raw).hexdigest()
        restored=restore_bundle(archive,binding['archive_sha256'],manifest_pin,binding['context'],output/'data',output,parent_directory=directory)
        directory.write_json('binding.json',binding)
    return restored


def materialize_data(restored,canonical_roots,output,workspace):
    output=canonical_path(output);workspace=canonical_path(workspace)
    files=merged_files(restored,workspace)
    groups=assigned(files,canonical_roots)
    with fresh_directory(workspace,output) as directory:
        bindings={}
        with directory.child('roots') as roots:
            for index,(logical,records) in enumerate(sorted(groups.items())):
                with roots.child(str(index).zfill(8)) as child:
                    _tree(child,records);bindings[logical]=str(child.path)
        verify_materialized(files,canonical_roots,bindings)
        value={'schema':'coverage-canonical-io-v1','canonical_roots':canonical_roots,'bindings':bindings}
        directory.write_json('bindings.json',value)
        record={'path':str(output/'bindings.json'),'sha256':sha256(output/'bindings.json')}
    from io_paths import load_io
    return load_io(record['path'],record['sha256']),record,files


def packet(restored,phase):
    from safe_bundle import unique_json
    rows=[(name,row) for name,row in restored['files'].items() if Path(name).name=='cohort.json']
    require(len(rows)==1,'cohort packet missing/ambiguous')
    name,row=rows[0];path=Path(row['physical'])
    require(sha256(path)==row['sha256'] and path.stat().st_size<=LIMITS.manifest,'cohort packet bytes differ')
    value=unique_json(path.read_bytes())
    require(set(value)=={'schema','phase','context','workspace','canonical_roots','source_snapshot','source_modes','anchor','producer','code_origin','source_binding'}
        and value['schema']=='coverage-cohort-packet-v1' and value['phase']==phase,'cohort packet schema/phase differs')
    return value


def inventory(client,context):
    endpoint=PREFIX+'/actions/runs/'+str(context['run_id'])+'/artifacts';rows=[];total=None
    for page in range(1,101):
        value=client.page(endpoint,page);count=value['total_count']
        require(type(count) is int and 0<count<=10000 and (total is None or total==count),'artifact pagination changed')
        total=count;require(isinstance(value['artifacts'],list) and len(value['artifacts'])<=100,'artifact page differs')
        rows+=value['artifacts'];require(len(rows)<=total,'extra artifacts')
        if len(rows)==total:break
        require(value['artifacts'],'missing artifact page')
    require(len(rows)==total and len({row['id'] for row in rows})==total,'artifact closure incomplete/duplicate')
    return rows


def discover(client,context,role,source_sha,manifest_sha=None):
    attempt=context['run_attempt']
    if role!='coverage' and attempt>1:
        attempt=producer_attempt(client,context,role,completed_job(client,context,role))
    name=role+'-'+context['source_head']+'-run-'+str(context['run_id'])+'-attempt-'+str(attempt)
    rows=[row for row in inventory(client,context) if row['name']==name]
    require(len(rows)==1,'exact attempt artifact missing/ambiguous')
    row=rows[0];require(row['digest'].startswith('sha256:'),'artifact server digest absent')
    result=metadata(client,context,role,row['id'],row['digest'][7:],manifest_sha,source_sha,all_prerequisites=role=='coverage')
    require(result['artifact']==row,'artifact primary lookup/list changed');return result


def unchanged(client,context,role,binding):
    actual=metadata(client,context,role,binding['artifact']['id'],binding['archive_sha256'],
        binding['manifest_sha256'],binding['context']['source_snapshot_sha256'],all_prerequisites=role=='coverage')
    require(actual==binding,'artifact/job primary metadata changed during use')
