"""UNIT private-selection and actual input sequence; never a real clipboard or SDK."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch
from native import clipboard_contract as clipboard
from native_contract import clipboard_case
from artifacts import InvalidEvidence


class FakeX11:
    def __init__(self,value=0):self.value=value;self.calls=[]
    def XOpenDisplay(self,name):self.calls.append(('open',name));return 1
    def XInternAtom(self,display,name,only):self.calls.append(('atom',name,only));return 2
    def XGetSelectionOwner(self,display,atom):self.calls.append(('owner',display,atom));return self.value
    def XCloseDisplay(self,display):self.calls.append(('close',display))


class Shared:
    def __init__(self):self.commands=[];self.events=[{'kind':'ime-state','source':'floem-kuc-runtime-frame','seq':1,'marked':False,'observed_at':10}];self.drafts=[];self.actions=[];self.moves=[];self.quits=[];self.mutate=None
    def wait_for(self,query,label,process=None):
        value=query()
        if not value:raise RuntimeError('UNIT fresh condition absent: '+label)
        return value
    @staticmethod
    def complete_state_lines(text):
        from native.focus.support_probe import complete_state_lines
        return complete_state_lines(text)
    def state_events(self,path):return deepcopy(self.events)
    def snapshot(self,path):
        rows=['KCU_IME_STATE '+json.dumps(v)+'\n' for v in self.events]
        rows+=['FOCUS_PROBE '+json.dumps(v)+'\n' for v in self.moves+self.quits]
        return ''.join(rows)

    def key(self,key):self.commands.append(['key',key])
    def command(self,argv,**kwargs):
        self.commands.append(argv);self.moves.append({'kind':'sdk-pointer-move','at':18,'value':{'x':int(argv[-2]),'y':int(argv[-1])}});self.events.append({'kind':'ime-state','source':'floem-kuc-runtime-frame','seq':2,'marked':False,'observed_at':20})
        if self.mutate=='draft':self.drafts.append({'value':'UNIT clipboard data'})
        elif self.mutate=='action':self.actions.append({'value':'UNIT Submit'})
    def entries(self,path,kind):return deepcopy({'draft':self.drafts,'typed-action':self.actions,'sdk-pointer-move':self.moves,'quit-requested':self.quits}[kind])
    def fresh(self,path,seq,at,marked):
        row=self.events[-1]
        return deepcopy(row) if row['seq']>seq and row.get('observed_at',0)>=at and row['marked'] is marked else None


class ClipboardContractTests(unittest.TestCase):
    def test_public_owner_query_observes_none_without_setting_selection(self):
        library=FakeX11()
        with patch.dict(os.environ,{'KCU_X11_HEADLESS':'1','DISPLAY':':99','WAYLAND_DISPLAY':''}),patch.object(clipboard.time,'time',return_value=10):
            result=clipboard.owner(library=library)
        self.assertEqual(result,{'selection':'CLIPBOARD','owner':0,'display':':99','observed_at':10})
        self.assertEqual(library.calls,[('open',None),('atom',b'CLIPBOARD',0),('owner',1,2),('close',1)])
        with patch.dict(os.environ,{'KCU_X11_HEADLESS':'0'}),self.assertRaises(RuntimeError):clipboard.owner(library=library)


    def test_actual_probe_orders_owner_ctrlV_pointer_fresh_frame_without_draft_or_action(self):
        shared=Shared();queries=iter([{'owner':0},{'owner':0}])
        with patch.object(clipboard.time,'time',return_value=15):result=clipboard.probe('55',object(),Path('/UNIT/log'),100,200,shared,shared.entries,shared.fresh,pointer_origin={'x':0,'y':0},query=lambda:next(queries))
        self.assertEqual(shared.commands,[['key','ctrl+v'],['xdotool','mousemove','--window','55','101','200']])
        self.assertEqual(result['before_seq'],1);self.assertEqual(result['after_frame']['seq'],2)
        self.assertEqual(result['draft_after'],[]);self.assertFalse(result['error_branch_measured'] if 'error_branch_measured' in result else False)

    def test_owner_present_stale_frame_or_changed_draft_action_never_passes(self):
        shared=Shared()
        with self.assertRaises(RuntimeError):clipboard.probe('55',None,Path('/UNIT/log'),1,2,shared,shared.entries,shared.fresh,pointer_origin={'x':0,'y':0},query=lambda:{'owner':1})
        self.assertEqual(shared.commands,[])
        for mode in ('draft','action'):
            shared=Shared();shared.mutate=mode
            with patch.object(clipboard.time,'time',return_value=15),self.assertRaises(RuntimeError):clipboard.probe('55',None,Path('/UNIT/log'),1,2,shared,shared.entries,shared.fresh,pointer_origin={'x':0,'y':0},query=lambda:{'owner':0})
        shared=Shared()
        with patch.object(clipboard.time,'time',return_value=99),self.assertRaises(RuntimeError):clipboard.probe('55',None,Path('/UNIT/log'),1,2,shared,shared.entries,shared.fresh,pointer_origin={'x':0,'y':0},query=lambda:{'owner':0})

    def test_receiver_refuses_omitted_owner_claimed_branch_stale_or_submit_receipt(self):
        query={'selection':'CLIPBOARD','owner':0,'display':':99','observed_at':1}
        value={'selection':'CLIPBOARD','key':'ctrl+v','before':query,'after':dict(query,observed_at=4),
            'input_fence':2,'key_finished_at':2.1,'pointer_started_at':2.2,'pointer_finished_at':2.4,
            'pointer_before_seq':1,'pointer_window_point':{'x':10,'y':84},'pointer_view_origin':{'x':0,'y':64},
            'pointer_ack':{'kind':'sdk-pointer-move','at':2.3,'value':{'x':10,'y':20}},'quit_observations':[],
            'before_seq':1,'after_frame':{'source':'floem-kuc-runtime-frame','seq':2,'marked':False,'observed_at':3},
            'draft_before':[],'draft_after':[],'actions_before':[],'actions_after':[],'error_branch_measured':False}
        value['latest_frame']=deepcopy(value['after_frame'])
        case={'started_at':0.5,'finished_at':5,'clipboard_noowner':value,'input_point':{'x':9,'y':84},
            'window_geometry':{'WIDTH':'1280','HEIGHT':'900'},'expected_composer':{'x':0,'y':0,'width':18,'height':40},
            'real_view_bounds':[{'value':{'name':'chat','geometry_source':'compute-layout-window-origin',
                'x0':0,'y0':0,'x1':1280,'y1':836,'layout_x0':0,'layout_y0':64,'layout_x1':1280,'layout_y1':900}}]};clipboard_case(case)
        for mutate in (lambda v:v['before'].update(owner=1),lambda v:v.update(error_branch_measured=True),
            lambda v:v['after_frame'].update(seq=1),lambda v:v['after_frame'].update(marked=True),lambda v:v['actions_after'].append('Submit')):
            bad=deepcopy(case);mutate(bad['clipboard_noowner'])
            with self.assertRaises(InvalidEvidence):clipboard_case(bad)


class ClipboardFailureReceiptTests(unittest.TestCase):
    def test_actual_draft_v_and_empty_callback_remain_failures_with_primary_values(self):
        for value in ('v',''):
            shared=Shared();receipt={};original=shared.command
            def command(argv,**kwargs):
                original(argv,**kwargs);shared.drafts.append({'kind':'draft','at':19,'value':value})
            shared.command=command
            with patch.object(clipboard.time,'time',return_value=15),self.assertRaisesRegex(RuntimeError,'changed input/action'):
                clipboard.probe('55',None,Path('/UNIT/log'),1,2,shared,shared.entries,shared.fresh,
                    pointer_origin={'x':0,'y':0},query=lambda:{'owner':0},receipt=receipt)
            self.assertEqual(receipt['draft_before'],[])
            self.assertEqual(receipt['draft_after'],[{'kind':'draft','at':19,'value':value}])
            self.assertEqual(receipt['actions_after'],[])
            self.assertEqual((receipt['before']['owner'],receipt['after']['owner']),(0,0))
            self.assertEqual(receipt['after_frame']['seq'],2)
            self.assertEqual(shared.commands,[['key','ctrl+v'],['xdotool','mousemove','--window','55','2','2']])

    def test_acquired_owner_is_preserved_and_not_normalized_to_zero(self):
        shared=Shared();receipt={};owners=iter([{'owner':0},{'owner':71}])
        with patch.object(clipboard.time,'time',return_value=15),self.assertRaises(RuntimeError):
            clipboard.probe('55',None,Path('/UNIT/log'),1,2,shared,shared.entries,shared.fresh,
                pointer_origin={'x':0,'y':0},query=lambda:next(owners),receipt=receipt)
        self.assertEqual(receipt['after']['owner'],71)
        self.assertEqual(receipt['draft_after'],[])

    def test_driver_passes_owned_receipt_and_unobserved_after_is_not_fabricated(self):
        import ast
        source=(Path(__file__).parent/'native/focus/driver.py').read_text();tree=ast.parse(source)
        call=next(n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='empty_clipboard_probe')
        keyword=next(n for n in call.keywords if n.arg=='receipt')
        self.assertEqual(ast.unparse(keyword.value),"result['clipboard_noowner']")
        self.assertIn("result['clipboard_noowner']={}",source)
        shared=Shared();receipt={}
        def broken(key):raise RuntimeError('UNIT key delivery failed')
        shared.key=broken
        with patch.object(clipboard.time,'time',return_value=15),self.assertRaisesRegex(RuntimeError,'key delivery'):
            clipboard.probe('55',None,Path('/UNIT/log'),1,2,shared,shared.entries,shared.fresh,
                pointer_origin={'x':0,'y':0},query=lambda:{'owner':0},receipt=receipt)
        self.assertEqual(receipt['before']['owner'],0)
        self.assertNotIn('after',receipt);self.assertNotIn('draft_after',receipt)
