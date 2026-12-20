"""UNIT public X11 lifecycle only; fake process/clock/library, no SDK or GUI."""
import ctypes
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from native.window_lifecycle import Event,delete_window,interactive


class FakeX11:
    def __init__(self):self.events=[];self.closed=0;self.sent=1
    def XOpenDisplay(self,name):return 123
    def XInternAtom(self,display,name,only_existing):return {b'WM_PROTOCOLS':11,b'WM_DELETE_WINDOW':12}[name]
    def XSendEvent(self,display,window,propagate,mask,pointer):
        event=ctypes.cast(pointer,ctypes.POINTER(Event)).contents.message
        self.events.append((display,window,propagate,mask,event.type,event.window,event.message_type,event.format,event.data.l[0],event.data.l[1]))
        return self.sent
    def XFlush(self,display):pass
    def XCloseDisplay(self,display):self.closed+=1


class Clock:
    def __init__(self):self.now=0
    def __call__(self):return self.now
    def sleep(self,seconds):self.now+=seconds


class Child:
    pid=321
    def __init__(self,code=0):self.code=code;self.waits=[];self.early=None
    def poll(self):return self.early
    def wait(self,timeout):self.waits.append(timeout);return self.code


class WindowLifecycleTests(unittest.TestCase):
    def test_standard_wm_delete_message_uses_exact_window_pid_and_protocol(self):
        x11=FakeX11()
        result=delete_window('77',321,lambda argv:'WM_PROTOCOLS(ATOM): WM_DELETE_WINDOW\n_NET_WM_PID(CARDINAL) = 321',library=x11)
        self.assertTrue(result['delivered']);self.assertEqual(x11.events,[(123,77,0,0,33,77,11,32,12,0)])
        self.assertEqual(x11.closed,1)

    def test_wrong_pid_missing_protocol_and_send_failure_never_count_as_close(self):
        for body in ('WM_PROTOCOLS(ATOM): WM_DELETE_WINDOW\n_NET_WM_PID(CARDINAL) = 999','_NET_WM_PID(CARDINAL) = 321'):
            x11=FakeX11()
            with self.subTest(body=body),self.assertRaises(RuntimeError):delete_window('77',321,lambda argv:body,library=x11)
            self.assertFalse(x11.events)
        x11=FakeX11();x11.sent=0
        with self.assertRaises(RuntimeError):delete_window('77',321,lambda argv:'WM_PROTOCOLS(ATOM): WM_DELETE_WINDOW\n_NET_WM_PID(CARDINAL) = 321',library=x11)
        self.assertEqual(x11.closed,1)

    def lifecycle(self,*,code=0,blank=False,early=False,close_error=False,colors=None):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup);root=Path(temporary.name)
        clock=Clock();child=Child(code);child.early=0 if early else None;calls=[]
        def run(argv,**kwargs):
            calls.append(argv)
            if argv[0]=='xdotool':return '77'
            if argv[0]=='import':Path(argv[-1]).write_bytes(b'UNIT pixels');return ''
            if argv[0]=='identify':
                count=next(colors) if colors is not None else (1 if blank else 10)
                return f'1280 900 {count} UNIT-signature'
            raise AssertionError('unexpected UNIT window argv')
        def close(window,pid,run,**kwargs):
            if close_error:raise RuntimeError('UNIT close failed')
            return {'protocol':'WM_DELETE_WINDOW','window':window,'pid':pid,'delivered':True}
        with patch.dict(os.environ,{'KCU_X11_HEADLESS':'1'},clear=True):
            result=interactive(child,root/'observed',run,clock=clock,pause=clock.sleep,delete=close)
        return result,child,clock,calls

    def test_actual_helper_requires_stable_real_paint_then_natural_exit_within30(self):
        result,child,clock,calls=self.lifecycle()
        self.assertEqual(result['exit'],0);self.assertEqual(len(result['paint_observations']),2)
        self.assertTrue(0<child.waits[0]<=30);self.assertLess(clock.now,30)
        self.assertEqual(calls[0],['xdotool','search','--all','--onlyvisible','--pid','321','--name','^KCU Storybook$'])

    def test_blank_early_forced_or_failed_close_is_not_success(self):
        for kwargs in ({'blank':True},{'early':True},{'code':-15},{'close_error':True}):
            with self.subTest(kwargs=kwargs),self.assertRaises(RuntimeError):self.lifecycle(**kwargs)

    def test_startup_precedes_two_new_frames_and_later_blank_fails(self):
        result,_,_,_=self.lifecycle(colors=iter([1,220,220,220]))
        self.assertEqual([p['colors'] for p in result['presentation_probes']],[1,220])
        self.assertEqual([p['colors'] for p in result['paint_observations']],[220,220])
        with self.assertRaisesRegex(RuntimeError,'lost after presentation'):
            self.lifecycle(colors=iter([220,220,1,220,220]))
