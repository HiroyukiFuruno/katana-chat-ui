"""Bounded public X11 window observation and WM_DELETE_WINDOW, never forced success."""
import ctypes
import os
from pathlib import Path
import re
import subprocess
import time


class MessageData(ctypes.Union):
    _fields_=[('b',ctypes.c_char*20),('s',ctypes.c_short*10),('l',ctypes.c_long*5)]


class ClientMessage(ctypes.Structure):
    _fields_=[('type',ctypes.c_int),('serial',ctypes.c_ulong),('send_event',ctypes.c_int),('display',ctypes.c_void_p),
        ('window',ctypes.c_ulong),('message_type',ctypes.c_ulong),('format',ctypes.c_int),('data',MessageData)]


class Event(ctypes.Union):
    _fields_=[('message',ClientMessage),('pad',ctypes.c_long*24)]


def x11_library():
    library=ctypes.CDLL('libX11.so.6')
    library.XOpenDisplay.argtypes=[ctypes.c_char_p];library.XOpenDisplay.restype=ctypes.c_void_p
    library.XInternAtom.argtypes=[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_int];library.XInternAtom.restype=ctypes.c_ulong
    library.XSendEvent.argtypes=[ctypes.c_void_p,ctypes.c_ulong,ctypes.c_int,ctypes.c_long,ctypes.POINTER(Event)];library.XSendEvent.restype=ctypes.c_int
    library.XFlush.argtypes=[ctypes.c_void_p];library.XCloseDisplay.argtypes=[ctypes.c_void_p]
    return library


def delete_window(window,pid,run,*,library=None,timeout=None):
    if not re.fullmatch('[1-9][0-9]*',str(window)) or type(pid) is not int or pid<=0:raise RuntimeError('invalid native window/PID')
    protocols=run(['xprop','-id',str(window),'WM_PROTOCOLS','_NET_WM_PID'])
    matches=re.findall(r'^_NET_WM_PID\(CARDINAL\) = ([0-9]+)$',protocols,re.MULTILINE)
    if 'WM_DELETE_WINDOW' not in protocols or matches!=[str(pid)]:raise RuntimeError('window protocol/PID does not belong to this child')
    library=x11_library() if library is None else library
    display=library.XOpenDisplay(None)
    if not display:raise RuntimeError('private X11 display is unavailable')
    try:
        protocol=library.XInternAtom(display,b'WM_PROTOCOLS',1);delete=library.XInternAtom(display,b'WM_DELETE_WINDOW',1)
        if not protocol or not delete:raise RuntimeError('WM_DELETE_WINDOW protocol atom missing')
        event=Event();event.message.type=33;event.message.send_event=1;event.message.display=display
        event.message.window=int(window);event.message.message_type=protocol;event.message.format=32
        event.message.data.l[0]=delete;event.message.data.l[1]=0
        if library.XSendEvent(display,int(window),0,0,ctypes.byref(event))==0:raise RuntimeError('WM_DELETE_WINDOW send failed')
        library.XFlush(display)
        return {'window':str(window),'pid':pid,'protocol':'WM_DELETE_WINDOW','delivered':True,'protocols':protocols}
    finally:library.XCloseDisplay(display)


def capture(window,image,run,deadline,clock):
    import hashlib
    run(['import','-window',window,str(image)],timeout=max(0.001,deadline-clock()))
    width,height,colors,signature=run(['identify','-format','%w %h %k %#',str(image)],timeout=max(0.001,deadline-clock())).split()
    return {'width':int(width),'height':int(height),'colors':int(colors),'signature':signature,
            'path':str(image),'sha256':hashlib.sha256(image.read_bytes()).hexdigest()}


def interactive(process,out,run,*,clock=time.monotonic,pause=time.sleep,delete=delete_window,seconds=30,started=None):
    if seconds!=30:raise RuntimeError('interactive native deadline is fixed at 30 seconds')
    if os.environ.get('KCU_X11_HEADLESS')!='1' or os.environ.get('WAYLAND_DISPLAY'):raise RuntimeError('private Xvfb required')
    deadline=(clock() if started is None else started)+seconds;out=Path(out);out.mkdir();window=None;previous=None;observations=[]
    probes=[]
    startup=out.parent/'storybook-presentation-probes'
    startup.mkdir()
    while clock()<deadline:
        if process.poll() is not None:raise RuntimeError('interactive child exited before real window/paint/close')
        if window is None:
            try:windows=run(['xdotool','search','--all','--onlyvisible','--pid',str(process.pid),'--name','^KCU Storybook$'],timeout=max(0.001,deadline-clock())).split()
            except subprocess.CalledProcessError:windows=[]
            if len(windows)==1:window=windows[0]
            elif len(windows)>1:raise RuntimeError('interactive window is ambiguous')
        elif not probes or probes[-1]['colors']<=1:
            # X11 で窓が表示された時点では初回描画がまだ提示されていない場合がある。
            row=capture(window,startup/f'{len(probes):04}.png',run,deadline,clock)
            probes.append(row)
            if (row['width'],row['height'])!=(1280,900):
                raise RuntimeError('interactive startup geometry differs')
        else:
            image=out/(str(len(observations)).zfill(4)+'.png')
            row=capture(window,image,run,deadline,clock)
            observations.append(row)
            if (row['width'],row['height'])!=(1280,900) or row['colors']<=1:
                raise RuntimeError('interactive paint lost after presentation')
            if previous==row['signature']:
                remaining=deadline-clock()
                if remaining<=0:raise RuntimeError('interactive paint consumed close deadline')
                close=delete(window,process.pid,run,timeout=remaining)
                remaining=deadline-clock()
                if remaining<=0:raise RuntimeError('interactive close deadline expired')
                code=process.wait(timeout=remaining)
                if code!=0:raise RuntimeError('interactive child did not naturally exit zero')
                return {'presentation_probes':probes,'paint_observations':observations,'close':close,'exit':code,'normal_close':True,'timeout_seconds':30}
            previous=row['signature']
        pause(min(0.1,max(0,deadline-clock())))
    raise RuntimeError('interactive native lifecycle exceeded 30 seconds')


def bounded_delete(window,pid,run,*,timeout):
    import json
    import sys
    argv=[sys.executable,'-I','-S','-B',str(Path(__file__).resolve()),'--wm-delete',str(window),'--pid',str(pid)]
    text=run(argv,timeout=timeout)
    result=json.loads(text)
    if result['protocol']!='WM_DELETE_WINDOW' or result['pid']!=pid or result['window']!=str(window) or result['delivered'] is not True:
        raise RuntimeError('WM_DELETE sender receipt differs')
    result['sender_argv']=argv
    return result


if __name__=='__main__':
    import argparse
    import json
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--wm-delete',required=True);parser.add_argument('--pid',type=int,required=True)
    args=parser.parse_args()
    def query(argv):return subprocess.check_output(argv,text=True,timeout=30).strip()
    if os.environ.get('KCU_X11_HEADLESS')!='1' or os.environ.get('WAYLAND_DISPLAY'):raise RuntimeError('private display required')
    print(json.dumps(delete_window(args.wm_delete,args.pid,query)))
