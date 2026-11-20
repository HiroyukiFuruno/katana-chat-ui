"""Observe a private-display empty CLIPBOARD, then normal SDK Ctrl+V and paint."""
import ctypes
import os
import math
import json
import time


def owner(*,library=None):
    if os.environ.get('KCU_X11_HEADLESS')!='1' or os.environ.get('WAYLAND_DISPLAY') or not os.environ.get('DISPLAY'):
        raise RuntimeError('private Xvfb required for clipboard observation')
    if library is None:
        library=ctypes.CDLL('libX11.so.6')
        library.XOpenDisplay.argtypes=[ctypes.c_char_p];library.XOpenDisplay.restype=ctypes.c_void_p
        library.XInternAtom.argtypes=[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_int];library.XInternAtom.restype=ctypes.c_ulong
        library.XGetSelectionOwner.argtypes=[ctypes.c_void_p,ctypes.c_ulong];library.XGetSelectionOwner.restype=ctypes.c_ulong
        library.XCloseDisplay.argtypes=[ctypes.c_void_p]
    display=library.XOpenDisplay(None)
    if not display:raise RuntimeError('private clipboard display unavailable')
    try:
        atom=library.XInternAtom(display,b'CLIPBOARD',0)
        if not atom:raise RuntimeError('CLIPBOARD atom unavailable')
        return {'selection':'CLIPBOARD','owner':int(library.XGetSelectionOwner(display,atom)),'display':os.environ['DISPLAY'],'observed_at':time.time()}
    finally:library.XCloseDisplay(display)




def observations(text,shared):
    moves=[];quits=[]
    frames=[r for r in shared.complete_state_lines(text) if r['source']=='floem-kuc-runtime-frame']
    for line in text.splitlines(keepends=True):
        if not line.endswith('\n'):continue
        if line.startswith('FOCUS_PROBE '):
            row=json.loads(line[len('FOCUS_PROBE '):])
            if set(row)!={'kind','at','value'} or type(row['at']) not in (int,float) or not math.isfinite(row['at']):
                raise RuntimeError('invalid actual SDK observation')
            if row['kind']=='sdk-pointer-move':moves.append(row)
            elif row['kind']=='quit-requested':quits.append(row)
    return moves,quits,frames


def pointer_frame(log,process,receipt,shared,entries,fresh_marked):
    moves,quits,frames=observations(shared.snapshot(log),shared)
    moves=moves[receipt['pointer_before_count']:]
    receipt.update(pointer_candidates=moves,quit_observations=quits)
    if frames:receipt['latest_frame']=frames[-1]
    if quits:raise RuntimeError('private app requested quit before pointer paint completion')
    point=receipt['pointer_window_point'];origin=receipt['pointer_view_origin']
    expected={'x':point['x']-origin['x'],'y':point['y']-origin['y']}
    matching=[r for r in moves if r['at']>=receipt['pointer_started_at'] and r['value']==expected]
    if not matching:return None
    ack=matching[-1];receipt['pointer_ack']=ack
    frame=frames[-1] if frames else None
    if frame and frame['seq']>receipt['pointer_before_seq'] and frame['observed_at']>=ack['at'] and frame['marked'] is False:
        return frame
    return None


def save_after(log,receipt,entries,query):
    receipt['draft_after']=entries(log,'draft');receipt['actions_after']=entries(log,'typed-action')
    try:receipt['after']=query()
    except Exception as error:
        receipt['after_query_error']=str(error)
        raise


def probe(window,process,log,x,y,shared,entries,fresh_marked,*,pointer_origin,query=owner,receipt=None):
    receipt={} if receipt is None else receipt
    receipt.update(selection='CLIPBOARD',key='ctrl+v',error_branch_measured=False)
    before=shared.wait_for(lambda:[r for r in shared.state_events(log) if r['source']=='floem-kuc-runtime-frame'], 'initial private input frame',process)[-1]
    drafts=entries(log,'draft');actions=entries(log,'typed-action')
    receipt.update(before_frame=before,before_seq=before['seq'],draft_before=drafts,actions_before=actions)
    if drafts or actions or before['marked']:raise RuntimeError('empty-paste precondition is not initial unmarked empty input')
    if set(pointer_origin)!={'x','y'} or not all(type(v) in (int,float) and math.isfinite(v) for v in pointer_origin.values()):
        raise RuntimeError('measured pointer view origin is required')
    observation=query();receipt['before']=observation
    if observation['owner']!=0:raise RuntimeError('private clipboard already has an owner; no error-branch claim')
    receipt['input_fence']=time.time()
    shared.key('ctrl+v');receipt['key_finished_at']=time.time()
    receipt['pointer_before_seq']=max(r['seq'] for r in shared.state_events(log) if r['source']=='floem-kuc-runtime-frame')
    receipt['pointer_before_count']=len(entries(log,'sdk-pointer-move'))
    receipt['pointer_window_point']={'x':int(x)+1,'y':int(y)}
    receipt['pointer_view_origin']=dict(pointer_origin)
    receipt['pointer_started_at']=time.time()
    try:
        shared.command(['xdotool','mousemove','--window',window,str(int(x)+1),str(int(y))],check=True)
        receipt['pointer_finished_at']=time.time()
        frame=shared.wait_for(lambda:pointer_frame(log,process,receipt,shared,entries,fresh_marked),'actual pointer ack then same input fresh paint',process)
        receipt['after_frame']=frame
    except Exception as error:
        receipt['pointer_phase_error']=str(error)
        save_after(log,receipt,entries,query)
        raise
    save_after(log,receipt,entries,query)
    if receipt['after']['owner']!=0 or receipt['draft_after']!=drafts or receipt['actions_after']!=actions:
        raise RuntimeError('empty private clipboard paste changed input/action or acquired owner')
    return receipt
