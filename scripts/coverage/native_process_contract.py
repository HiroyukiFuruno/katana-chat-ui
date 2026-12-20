"""Primary process, image and raw-profile contracts."""
import json
import math
from pathlib import Path
import re
from artifacts import check_artifact, require
from io_paths import io_operation


def image_id(value):
    require(isinstance(value,str) and re.fullmatch(r'sha256:[0-9a-f]{64}',value),'immutable native image ID required')
    return value


def interval(record):
    pair=[record['started_at'],record['finished_at']]
    require(all(type(v) in (int,float) and math.isfinite(v) for v in pair) and 0<pair[0]<=pair[1],'native interval differs')
    return pair


def normal(record):
    require(type(record['exit']) is int and record['exit']==0 and record['normal_close'] is True
        and type(record['pid']) is int and record['pid']>0 and 'cleanup_signal' not in record,'native normal flush missing')
    return interval(record)


def docker_run(argv,image):
    require(argv[:2]==['docker','run'],'native stage is not Docker run')
    switches={'--rm','--read-only','--init'}
    valued={'--pull','--network','--cpus','--user','--mount','--tmpfs','--env','--entrypoint','--name'}
    index=2
    while index<len(argv) and argv[index].startswith('--'):
        option=argv[index]
        require(option in switches|valued,'unexpected native Docker option')
        index+=1 if option in switches else 2
    require(index<len(argv) and argv[index]==image and argv.count(image)==1,'native stage used a tag/different image')
    return argv[index+1:]


def validate_image_receipt(receipt,image):
    commands=receipt['commands'];require(len(commands)==4,'native image primary commands incomplete')
    require(all(type(c['exit']) is int and c['exit']==0 for c in commands),'native image primary command failed')
    require(commands[0]['argv']==['docker','pull','--platform','linux/arm64','rust:1.100.1-bookworm']
        and commands[1]['argv']==['docker','image','inspect','rust:1.100.1-bookworm']
        and commands[3]['argv']==['docker','image','inspect',image],'native image primary argv differs')
    base=json.loads(commands[1]['stdout_text']);actual=json.loads(commands[3]['stdout_text'])
    require(not commands[1]['stderr_text'] and not commands[3]['stderr_text'] and len(base)==len(actual)==1,'native image inspect incomplete')
    require(base[0]['Id']==receipt['base_image_id'] and receipt['base_repo_digest'] in base[0]['RepoDigests']
        and receipt['versioned_base'] in base[0]['RepoTags'],'native base primary metadata differs')
    require(all(row['Os']=='linux' and row['Architecture']=='arm64' for row in (base[0],actual[0]))
        and actual[0]['Id']==image==receipt['iidfile_text'].strip(),'native image primary ID/architecture differs')
    argv=commands[2]['argv'];require('--iidfile' in argv,'native image iidfile absent')
    expected=['docker','build','--platform','linux/arm64','--cpu-period','100000','--cpu-quota','200000',
        '--file','scripts/coverage/native/Dockerfile','--build-arg','NATIVE_BASE_IMAGE='+receipt['base_repo_digest'],
        '--iidfile',argv[argv.index('--iidfile')+1],'scripts/coverage/native']
    require(argv==expected,'native image build argv/immutable base differs')


@io_operation
def profiles(record,kind,root,*,io=None):
    low,high=normal(record);result=[]
    require(record['LLVM_PROFILE_FILE']=='/artifacts/native-profiles/'+kind+'-%p-%m.profraw','native profile environment differs')
    require(record['profiles'],'native raw missing')
    for profile in record['profiles']:
        name=Path(profile['path']).name
        require(profile['path']=='/artifacts/native-profiles/'+name and re.fullmatch(re.escape(kind)+'-'+str(record['pid'])+r'-[0-9]+(?:_[0-9]+)?\.profraw',name),'native raw PID/path differs')
        physical=check_artifact({'path':str(root/'native-profiles'/name),'sha256':profile['sha256']},io=io)
        require(type(profile['size']) is int and profile['size']==physical.stat().st_size>0,'native raw size differs')
        require(type(profile['mtime_ns']) is int and low*1e9<=profile['mtime_ns']<=high*1e9,'native raw freshness differs')
        result.append((profile['path'],profile['sha256']))
    require(len(set(result))==len(result),'duplicate case raw')
    return result
