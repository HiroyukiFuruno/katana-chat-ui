"""Native input, focus and interactive Storybook evidence contracts."""
import math
from pathlib import Path
import re
from artifacts import check_artifact, checked_json, require
from io_paths import io_operation
from native_roles import FOCUS_CASES, FOCUS_BINARY, focus_paths
from native_process_contract import profiles


@io_operation
def validate_focus_bindings(plan,records,builds,image,*,io=None):
    manifest=checked_json(records['focus-execution-manifest.json'],io=io)
    snapshot=checked_json(plan['source_snapshot'],io=io)
    paths_record=checked_json(records['execution-paths.json'],io=io)
    modern=paths_record['schema']=='native-execution-paths-v2'
    fields={'schema','source_snapshot','source_count','image_id','files'}|({'code_origin'} if modern else set())
    require(set(manifest)==fields
        and manifest['schema']==('floem-focus-native-execution-v3' if modern else 'floem-focus-native-execution-v2') and manifest['image_id']==image
        and manifest['source_snapshot']=={'container_path':'/artifacts/focus-source.json','sha256':plan['source_snapshot']['sha256']}
        and type(manifest['source_count']) is int and manifest['source_count']==len(snapshot),'focus source/image manifest differs')
    require(records['focus-source.json']['sha256']==plan['source_snapshot']['sha256']
        and checked_json(records['focus-source.json'],io=io)==snapshot,'focus source exact bytes differ')
    paths=focus_paths('/tools' if modern else '/workspace');require(set(manifest['files'])==set(paths),'exact focus execution roles required')
    for role,path in paths.items():
        record=manifest['files'][role];require(set(record)=={'container_path','sha256'} and record['container_path']==path,'focus role actual-use path differs')
        if path.startswith('/tools/'):
            origin=checked_json(records['code-origin.json'],io=io);expected=origin['scripts'][path[len('/tools/'):]]['sha256']
        elif path.startswith('/workspace/'):expected=snapshot[path[len('/workspace/'):]]
        elif role=='binary':expected=next(b['binary_sha256'] for b in builds if b['role']=='native_focus_contract')
        else:expected=records[Path(path).name]['sha256']
        require(record['sha256']==expected,'focus role SHA/source binding differs')
    if modern:require(manifest['code_origin']=={'container_path':'/artifacts/code-origin.json','sha256':records['code-origin.json']['sha256']},'focus T code-origin binding differs')
    sealed={'verified':True,'external_manifest_sha256':records['focus-execution-manifest.json']['sha256'],
        'source_count':len(snapshot),'locks':7}
    require(checked_json(records['seal-before.json'],io=io)==sealed and checked_json(records['seal-after.json'],io=io)==sealed,'focus before/after seal differs')
    exits=checked_json(records['seal-exits.json'],io=io)
    require(set(exits)=={'before_exit','entry_exit','after_exit'} and all(type(v) is int and v==0 for v in exits.values()),'focus execution/seals failed')
    require(not check_artifact(records['focus-abi.stderr'],io=io).read_bytes(),'focus ABI diagnostics')
    abi=check_artifact(records['focus-abi.stdout'],io=io).read_text()
    require(abi.strip() and 'not found' not in abi,'focus ABI unresolved')


@io_operation
def focus_case(case,build,root,image,*,io=None):
    require(case['case'] in FOCUS_CASES and case['status']=='passed'
        and case['marked_clear'] is True and case['draft_preserved'] is True
        and type(case['submit_count']) is int and case['submit_count']==0,'focus SDK contract failed')
    cleanup=case['app_cleanup']
    require(cleanup['natural_exit'] is True and type(cleanup['returncode']) is int and cleanup['returncode']==0
        and not cleanup.get('forced_cleanup') and cleanup['signal_attempted'] is False,'focus process did not naturally finish')
    require(case['argv']==[FOCUS_BINARY] and case['binary_sha256']==build['binary_sha256']
        and case['runtime_image_id']==image,'focus executed binary/image differs')
    return profiles(case,'focus-'+case['case'],root,io=io)


def input_geometry(case,chat):
    keys=('x0','y0','x1','y1','layout_x0','layout_y0','layout_x1','layout_y1')
    require(chat.get('geometry_source')=='compute-layout-window-origin'
        and all(type(chat.get(k)) in (int,float) and math.isfinite(chat[k]) for k in keys),
        'current finite compute-layout geometry required')
    require((chat['x1']-chat['x0'],chat['y1']-chat['y0'])==(1280,836)
        and (chat['layout_x1']-chat['layout_x0'],chat['layout_y1']-chat['layout_y0'])==(1280,836)
        and case.get('window_geometry',{}).get('WIDTH')=='1280'
        and case.get('window_geometry',{}).get('HEIGHT')=='900','native physical/view geometry differs')
    composer=case.get('expected_composer',{})
    require(all(type(composer.get(k)) in (int,float) and math.isfinite(composer[k]) for k in ('x','y','width','height'))
        and 0<=composer['x']<composer['x']+composer['width']<=1280
        and 0<=composer['y']<composer['y']+composer['height']<=836,'public measured composer geometry differs')
    x=chat['layout_x0']+composer['x']+min(composer['width']/2,200)
    y=chat['layout_y0']+composer['y']+composer['height']/2
    require(0<=x<1280 and 0<=y<900 and case['input_point']['x']==x and case['input_point']['y']==y,
        'input point was not derived from public composer and measured window origin')


def clipboard_case(case):
    value=case['clipboard_noowner'];before=value['before'];after=value['after'];frame=value['after_frame']
    require(value['selection']=='CLIPBOARD' and value['key']=='ctrl+v' and value['error_branch_measured'] is False
        and value['draft_before']==value['draft_after']==value['actions_before']==value['actions_after']==[],
        'empty private clipboard changed draft/action or claimed measured branch without LLVM')
    for row in (before,after):
        require(row['selection']=='CLIPBOARD' and type(row['owner']) is int and row['owner']==0
            and set(row)=={'selection','owner','display','observed_at'}
            and isinstance(row['display'],str) and re.fullmatch(':[0-9]+',row['display']),'private no-owner query differs')
    ack=value['pointer_ack'];point=value['pointer_window_point'];origin=value['pointer_view_origin']
    chat=next(row['value'] for row in reversed(case['real_view_bounds']) if row['value']['name']=='chat')
    input_geometry(case,chat)
    require(chat.get('geometry_source')=='compute-layout-window-origin'
        and point=={'x':int(case['input_point']['x'])+1,'y':int(case['input_point']['y'])}
        and origin=={'x':chat['layout_x0'],'y':chat['layout_y0']},'pointer command/view origin differs from actual input geometry')
    require(set(ack)=={'kind','at','value'} and ack['kind']=='sdk-pointer-move'
        and all(isinstance(row,dict) and set(row)=={'x','y'} and all(type(v) in (int,float) and math.isfinite(v) for v in row.values()) for row in (point,origin,ack['value']))
        and ack['value']=={'x':point['x']-origin['x'],'y':point['y']-origin['y']},'actual intended view-local pointer acknowledgement differs')
    require(before['display']==after['display'] and type(value['before_seq']) is int and value['before_seq']>=0
        and type(value['pointer_before_seq']) is int and value['pointer_before_seq']>=value['before_seq']
        and type(frame['seq']) is int and frame['seq']>value['pointer_before_seq'] and frame['marked'] is False
        and frame['source']=='floem-kuc-runtime-frame' and value['quit_observations']==[]
        and value['latest_frame']==frame,
        'fresh actual input frame after pointer missing or app already quit')
    times=[before['observed_at'],value['input_fence'],value['key_finished_at'],value['pointer_started_at'],ack['at'],frame['observed_at'],after['observed_at']]
    require(all(type(v) in (int,float) and math.isfinite(v) for v in times)
        and times==sorted(times) and case['started_at']<=times[0]<=times[-1]<=case['finished_at']
        and type(value['pointer_finished_at']) in (int,float) and math.isfinite(value['pointer_finished_at'])
        and value['pointer_started_at']<=value['pointer_finished_at']<=after['observed_at'],
        'private paste/pointer/paint interval differs')


@io_operation
def storybook_cases(probe,build,root,image,*,io=None):
    require([case['case'] for case in probe['cases']]==['smoke','interactive'],'both Storybook smoke and interactive cases required')
    require(len({case['pid'] for case in probe['cases']})==2,'Storybook case PID reused')
    collected=[]
    for case in probe['cases']:
        expected=[build['binary']]+(['--smoke'] if case['case']=='smoke' else [])
        require(case['argv']==expected and case['binary_sha256']==build['binary_sha256'] and case['runtime_image_id']==image,
            'Storybook actual case binary/argv/image differs')
        collected+=profiles(case,'storybook-'+case['case'],root,io=io)
        if case['case']=='interactive':
            require(case['finished_at']-case['started_at']<=30,'Storybook interactive exceeded original30s')
            life=case['lifecycle'];close=life['close'];rows=life['paint_observations']
            require(life['timeout_seconds']==30 and life['normal_close'] is True and type(life['exit']) is int and life['exit']==0
                and close['protocol']=='WM_DELETE_WINDOW' and close['delivered'] is True and close['pid']==case['pid'],
                'Storybook did not close naturally via public WM protocol')
            require(len(rows)>=2 and rows[-1]['signature']==rows[-2]['signature'],'Storybook stable actual paint missing')
            probes=life['presentation_probes']
            require(probes and probes[-1]['colors']>1,'Storybook presentation missing')
            for index,row in enumerate(probes):
                name=str(index).zfill(4)+'.png'
                require(row['width']==1280 and row['height']==900 and
                    (index==len(probes)-1 or row['colors']==1) and
                    row['path']=='/artifacts/storybook-presentation-probes/'+name,'Storybook presentation sequence differs')
                check_artifact({'path':str(root/'storybook-presentation-probes'/name),'sha256':row['sha256']},io=io)
            for index,row in enumerate(rows):
                require(row['width']==1280 and row['height']==900 and row['colors']>1
                    and row['path']=='/artifacts/storybook-interactive-frames/'+str(index).zfill(4)+'.png','Storybook paint geometry/path differs')
                check_artifact({'path':str(root/'storybook-interactive-frames'/Path(row['path']).name),'sha256':row['sha256']},io=io)
    require(sorted(collected)==sorted((row['path'],row['sha256']) for row in probe['profiles']),'Storybook aggregate lost/extra raw')
    return collected
