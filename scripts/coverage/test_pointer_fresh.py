"""UNIT actual producer/receiver boundary; no real SDK, GUI, clipboard or coverage."""
import ast
import json
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch
from artifacts import InvalidEvidence
from native import clipboard_contract as clipboard
from native.focus import support_probe
from native_contract import clipboard_case
from test_clipboard_contract import Shared
import test_native_roles as native_role_tests
from native_roles import FOCUS_DIAGNOSTICS,FOCUS_INPUT_OBSERVER,role_sources,spec


def receipt():
    value={'selection':'CLIPBOARD','key':'ctrl+v','error_branch_measured':False,
        'before':{'selection':'CLIPBOARD','owner':0,'display':':99','observed_at':1},
        'after':{'selection':'CLIPBOARD','owner':0,'display':':99','observed_at':5},
        'draft_before':[],'draft_after':[],'actions_before':[],'actions_after':[],
        'before_seq':1,'pointer_before_seq':2,'input_fence':2,'key_finished_at':2.2,
        'pointer_started_at':3,'pointer_finished_at':3.5,'pointer_window_point':{'x':101,'y':264},
        'pointer_view_origin':{'x':0,'y':64},'pointer_ack':{'kind':'sdk-pointer-move','at':3.2,'value':{'x':101,'y':200}},
        'quit_observations':[],'after_frame':{'source':'floem-kuc-runtime-frame','seq':3,'marked':False,'observed_at':4}}
    value['latest_frame']=deepcopy(value['after_frame'])
    return {'started_at':0,'finished_at':6,'clipboard_noowner':value,'input_point':{'x':100,'y':264},
        'window_geometry':{'WIDTH':'1280','HEIGHT':'900'},'expected_composer':{'x':0,'y':156,'width':200,'height':88},
        'real_view_bounds':[{'value':{'name':'chat','geometry_source':'compute-layout-window-origin',
            'x0':0,'y0':0,'x1':1280,'y1':836,'layout_x0':0,'layout_y0':64,'layout_x1':1280,'layout_y1':900}}]}


class PointerFreshTests(unittest.TestCase):
    def test_window_point_uses_current_ancestor_origin_and_rejects_resize_bounds(self):
        chat={'geometry_source':'compute-layout-window-origin','x0':0,'y0':0,'x1':1280,'y1':836,
            'layout_x0':0,'layout_y0':64,'layout_x1':1280,'layout_y1':900}
        composer={'x':360,'y':680,'width':560,'height':88}
        window={'WIDTH':'1280','HEIGHT':'900'}
        self.assertEqual(support_probe.view_input_point(chat,composer,window),(560,788))
        shifted=dict(chat,layout_x0=11,layout_y0=96,layout_x1=1291,layout_y1=932)
        self.assertEqual(support_probe.view_input_point(shifted,composer,window),(571,820))
        for changed in (dict(chat,geometry_source='on-resize-layout-rect'),
            dict(chat,layout_x1=0,layout_y1=0),dict(chat,layout_y0=float('nan'))):
            with self.subTest(changed=changed),self.assertRaises((ValueError,RuntimeError)):
                support_probe.view_input_point(changed,composer,window)

    def probe(self,shared,observed):
        with patch.object(clipboard.time,'time',return_value=15):
            return clipboard.probe('55',None,Path('/UNIT/log'),100,200,shared,shared.entries,shared.fresh,
                pointer_origin={'x':0,'y':0},query=lambda:{'owner':0},receipt=observed)

    def test_actual_sender_accepts_ack_then_new_frame_in_one_wait(self):
        shared=Shared();calls=[];original=shared.wait_for
        def wait(query,label,process=None):calls.append(label);return original(query,label,process)
        shared.wait_for=wait;observed={};self.probe(shared,observed)
        self.assertEqual(len(calls),2) # 初期frameとack→frameの単一wait。
        self.assertEqual(observed['pointer_ack']['value'],{'x':101,'y':200})
        self.assertGreater(observed['after_frame']['observed_at'],observed['pointer_ack']['at'])
        self.assertEqual(shared.commands,[['key','ctrl+v'],['xdotool','mousemove','--window','55','101','200']])

    def test_key_only_frame_missing_wrong_or_old_ack_and_quit_preserve_failure_values(self):
        for mode in ('no-ack','wrong-point','old-ack','pre-ack-frame','quit'):
            shared=Shared();original=shared.command;observed={}
            def command(argv,**kwargs):
                original(argv,**kwargs)
                if mode=='no-ack':shared.moves=[]
                elif mode=='wrong-point':shared.moves[-1]['value']['x']+=1
                elif mode=='old-ack':shared.moves[-1]['at']=14
                elif mode=='pre-ack-frame':shared.events[-1]['observed_at']=17
                elif mode=='quit':shared.quits=[{'kind':'quit-requested','at':19,'value':True}]
            shared.command=command
            with self.subTest(mode=mode),self.assertRaises(RuntimeError):self.probe(shared,observed)
            self.assertIn('pointer_candidates',observed);self.assertIn('latest_frame',observed)
            self.assertEqual(observed['after']['owner'],0);self.assertEqual(observed['draft_after'],[])
            self.assertNotIn('after_frame',observed)

    def test_receiver_rejects_original_pre_pointer_key_frame_and_ack_substitutions(self):
        clipboard_case(receipt())
        changes=[lambda v:v['after_frame'].update(observed_at=2.5),lambda v:v['after_frame'].update(seq=2),
            lambda v:v['pointer_ack'].update(at=2.5),lambda v:v['pointer_ack'].update(kind='sdk-key-down'),
            lambda v:v['pointer_ack']['value'].update(x=100),lambda v:v['pointer_view_origin'].update(y=0),
            lambda v:v.update(quit_observations=[{'kind':'quit-requested','at':3.9}]),
            lambda v:v.update(pointer_finished_at=0),lambda v:v['latest_frame'].update(seq=4,marked=True),lambda v:v['pointer_ack']['value'].update(x=float('nan'))]
        for change in changes:
            case=receipt();change(case['clipboard_noowner'])
            with self.subTest(change=change),self.assertRaises(InvalidEvidence):clipboard_case(case)
        for name in ('pointer_ack','pointer_before_seq','pointer_started_at'):
            case=receipt();case['clipboard_noowner'].pop(name)
            with self.subTest(name=name),self.assertRaises((KeyError,InvalidEvidence)):clipboard_case(case)

    def test_one_snapshot_prevents_quit_or_stale_frame_read_races(self):
        shared=Shared();observed={};calls=[];original=shared.snapshot
        def snapshot(path):calls.append(path);return original(path)
        shared.snapshot=snapshot
        def forbidden(*args):raise AssertionError('second log read must not select a different frame')
        # pointer_frameはfresh_markedやentriesを再readせず一つの完結snapshotを使う。
        shared.command(['xdotool','mousemove','--window','55','101','200'])
        observed.update(pointer_before_count=0,pointer_before_seq=1,pointer_started_at=15,
            pointer_window_point={'x':101,'y':200},pointer_view_origin={'x':0,'y':0})
        value=clipboard.pointer_frame(Path('/UNIT/log'),None,observed,shared,forbidden,forbidden)
        self.assertEqual(len(calls),1);self.assertEqual(value,observed['latest_frame'])
        shared.quits=[{'kind':'quit-requested','at':21,'value':True}]
        with self.assertRaises(RuntimeError):clipboard.pointer_frame(Path('/UNIT/log'),None,observed,shared,forbidden,forbidden)

    def test_receiver_rejects_self_consistent_point_origin_ack_rebinding(self):
        case=receipt();value=case['clipboard_noowner']
        value['pointer_window_point']['x']+=50;value['pointer_view_origin']['x']+=20;value['pointer_ack']['value']['x']+=30
        with self.assertRaises(InvalidEvidence):clipboard_case(case)
        case=receipt();case['real_view_bounds'][0]['value']['geometry_source']='on-resize-layout-rect'
        with self.assertRaises(InvalidEvidence):clipboard_case(case)

    def test_receiver_recomputes_full_geometry_and_public_composer_target(self):
        clipboard_case(receipt())
        for field in ('x0','y0','x1','y1','layout_x0','layout_y0','layout_x1','layout_y1'):
            case=receipt();case['real_view_bounds'][0]['value'][field]=float('nan')
            with self.subTest(field=field),self.assertRaises(InvalidEvidence):clipboard_case(case)
        mutations=[lambda c:c.pop('expected_composer'),lambda c:c['expected_composer'].update(height=0),
            lambda c:c['expected_composer'].update(y=900),lambda c:c['window_geometry'].update(WIDTH='900'),
            lambda c:c['real_view_bounds'][0]['value'].update(layout_x1=0),
            lambda c:c['input_point'].update(x=101)]
        for change in mutations:
            case=receipt();change(case)
            with self.subTest(change=change),self.assertRaises(InvalidEvidence):clipboard_case(case)

    def test_atomic_snapshot_keeps_existing_strict_trace_parser(self):
        import json
        shared=Shared();good={'kind':'ime-state','source':'floem-kuc-runtime-frame','seq':1,'marked':False,'observed_at':10}
        for field,value in (('kind','wrong'),('seq',True),('seq',1.5),('marked',0),('observed_at',float('nan'))):
            row=dict(good);row[field]=value
            with self.subTest(field=field,value=value),self.assertRaises(ValueError):
                clipboard.observations('KCU_IME_STATE '+json.dumps(row)+'\n',shared)
        text=''.join('KCU_IME_STATE '+json.dumps(dict(good,seq=seq))+'\n' for seq in (2,1))
        with self.assertRaises(ValueError):clipboard.observations(text,shared)
        # 未完末尾だけは既存仕様通り無視し、完結した先行frameを保持する。
        prefix='KCU_IME_STATE '+json.dumps(good)+'\n'
        self.assertEqual(clipboard.observations(prefix+'KCU_IME_STATE {',shared)[2],[good])

    def test_same_id_public_observer_only_requests_actual_paint_under_private_probe(self):
        root=Path(__file__).resolve().parents[2]
        source=(root/'tools/manual-host-floem/examples/native_focus_contract/input_observer.rs').read_text()
        self.assertIn('observe_input(self.inner.id(), event);',source)
        self.assertIn('self.inner.event_before_children(cx, event)',source)
        self.assertIn('Event::PointerMove(pointer) => observe_pointer(id, pointer)',source)
        self.assertIn('id.request_paint();',source)
        self.assertLess(source.index('KCU_PRIVATE_FOCUS_PROBE'),source.index('Event::PointerMove(pointer)'))
        self.assertNotIn('request_focus()',source)
        code=(root/'scripts/coverage/native/clipboard_contract.py').read_text()
        tree=ast.parse(code)
        assigns=[n for n in ast.walk(tree) if isinstance(n,ast.Assign) and any(ast.unparse(t)=="receipt['pointer_started_at']" for t in n.targets)]
        self.assertEqual(len(assigns),1)


class ObserverClosureTests(unittest.TestCase):
    setUp=native_role_tests.NativeFourRoleTests.setUp
    validate=native_role_tests.NativeFourRoleTests.validate
    mutate=native_role_tests.NativeFourRoleTests.mutate
    # 既存fullvalidator fixtureのpositive/negativeを同じ入口で実行する。
    def test_observer_adds_requirement_and_keeps_main_and_diagnostics(self):
        self.assertEqual(role_sources('native_focus_contract'),(spec('native_focus_contract')['source'],FOCUS_DIAGNOSTICS,FOCUS_INPUT_OBSERVER))
        self.validate()

    def test_rehashed_helper_omission_or_rebinding_is_rejected(self):
        self.mutate('build-results.json',lambda rows:rows[-1]['source_files'].update({FOCUS_INPUT_OBSERVER:'0'*64}))
        with self.assertRaises(InvalidEvidence):self.validate()

    def test_both_existing_diagnostics_and_added_observer_cannot_be_omitted(self):
        original=json.loads((self.f.origin/'native/build-results.json').read_text())
        for helper in (FOCUS_DIAGNOSTICS,FOCUS_INPUT_OBSERVER):
            self.mutate('build-results.json',lambda rows:rows[-1]['source_files'].pop(helper))
            with self.subTest(helper=helper),self.assertRaises(InvalidEvidence):self.validate()
            self.mutate('build-results.json',lambda rows:rows.__setitem__(slice(None),deepcopy(original)))
