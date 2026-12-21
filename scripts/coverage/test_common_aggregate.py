"""UNIT full byte-preserving producer catalogs -> mapped common official engine."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from common import artifact,source_modes
from unit_common_chain import EngineFixture
from unit_v7_fixture import CODE_ROOT
from chain_aggregate import aggregate
from chain_artifacts import packet
from chain_package import roots_for
from io_paths import IdentityIO
from package_bundle import producer_catalog,stage_catalog


def flat(records):
    result={}
    for record in records:
        path=Path(record['path']);result[str(path)]={'physical':str(path),'sha256':record['sha256'],'size':path.stat().st_size,
            'mode':'100755' if path.stat().st_mode&0o100 else '100644'}
    return result


class AggregateChainTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup);self.root=Path(temporary.name).resolve()
        self.e=EngineFixture(self.root,ci=True);e=self.e;f=e.f
        # Catalogs are fixture data only. Git/object store is never transported.
        mac=[artifact(p) for p in sorted(f.origin.rglob('*')) if p.is_file() and not p.is_relative_to(f.origin/'native')]
        mac += [dict(path=str(f.workspace/name),sha256=digest) for name,digest in f.snapshot.items()]
        native,_,_=producer_catalog('native',f.origin/'native',f.workspace,io=IdentityIO())
        roots=sorted([str(f.workspace),str(f.origin)])
        modes=e.run['source_modes'];origin=artifact(f.origin/'native/code-origin.json')
        self.mac_packet={'schema':'coverage-cohort-packet-v1','phase':'mac','context':e.context,'workspace':str(f.workspace),
            'canonical_roots':roots,'source_snapshot':f.anchor['source_snapshot'],'source_modes':modes,
            'anchor':f.anchor_record,'producer':None,'code_origin':origin,'source_binding':{'base_head':e.git.head}}
        self.native_packet=dict(self.mac_packet,phase='native',producer=e.native_record)
        mp=f.file('mac-packet/cohort.json',self.mac_packet);np=f.file('native/cohort.json',self.native_packet)
        mac.append(mp);native.append(dict(np,mode='100644'))
        self.restored={'mac':{'files':flat(mac),'manifest_sha256':'c'*64},'native':{'files':flat(native),'manifest_sha256':'d'*64}}
        self.output=f.workspace.parent/'tmp/coverage-required/common/123-1';self.output.mkdir(parents=True)

    def run_aggregate(self):
        with patch('subprocess.run',side_effect=self.e.subprocess):return aggregate(self.restored,self.e.context,self.e.f.workspace,CODE_ROOT,self.output)

    def test_actual_mapped_aggregate_keeps_source_rawJSON_bytes_and_all_raw_and_1000(self):
        before={name:Path(row['physical']).read_bytes() for group in self.restored.values() for name,row in group['files'].items()}
        packaged,status,summary=self.run_aggregate();self.assertEqual(status,0)
        self.assertEqual(summary['context'],self.e.context);self.assertEqual(summary['inputs'],{'mac':'c'*64,'native':'d'*64})
        bundle=json.loads((Path(packaged['bundle_directory'])/'bundle.json').read_text())
        catalog={row['canonical']:row for row in bundle['files']}
        raws=[name for name in catalog if name.endswith('.profraw')];self.assertEqual(len(raws),7)
        for name,raw in before.items():self.assertEqual(hashlib.sha256(raw).hexdigest(),catalog[name]['sha256'])
        self.assertFalse(bundle['context'].get('approved',False));self.assertEqual(bundle['context']['producer'],'coverage')
        self.assertTrue(self.e.f.invocations)

    def test_mixed_attempt_or_head_packet_is_rejected_before_any_collect(self):
        value=deepcopy(self.native_packet);value['context']=dict(value['context'],run_attempt=2)
        path=self.e.f.origin/'native/cohort.json';path.write_text(json.dumps(value));row=self.restored['native']['files'][str(path)];row.update(sha256=artifact(path)['sha256'],size=path.stat().st_size)
        from artifacts import InvalidEvidence
        with self.assertRaisesRegex(InvalidEvidence,'cohort differs'):self.run_aggregate()
        self.assertEqual(self.e.f.invocations,[])

    def test_native_rerun_can_use_the_original_confirmed_mac_measurement(self):
        current=dict(self.e.context,run_attempt=2)
        path=self.e.f.origin/'native/cohort.json'
        path.write_text(json.dumps(dict(self.native_packet,context=current)))
        row=self.restored['native']['files'][str(path)]
        row.update(sha256=artifact(path)['sha256'],size=path.stat().st_size)
        attempts={'mac-workspace-all-features':1,'native':2}
        with patch('subprocess.run',side_effect=self.e.subprocess):
            _,status,summary=aggregate(
                self.restored,current,self.e.f.workspace,CODE_ROOT,self.output,attempts=attempts)
        self.assertEqual(status,0)
        self.assertEqual(summary['context'],current)

    def test_only_primary_confirmed_producers_can_feed_a_later_aggregate(self):
        current=dict(self.e.context,run_attempt=2)
        attempts={'mac-workspace-all-features':1,'native':1}
        with patch('subprocess.run',side_effect=self.e.subprocess):
            packaged,status,summary=aggregate(
                self.restored,current,self.e.f.workspace,CODE_ROOT,self.output,attempts=attempts)
        self.assertEqual(status,0)
        self.assertEqual(summary['context'],current)
        self.assertEqual(summary['inputs'],{'mac':'c'*64,'native':'d'*64})
        manifest=json.loads((Path(packaged['bundle_directory'])/'bundle.json').read_bytes())
        self.assertEqual(manifest['context']['run_attempt'],2)

    def test_canonical_file_conflict_after_rehash_is_rejected_without_code_import(self):
        name=str(self.e.f.workspace/'Cargo.lock');row=self.restored['native']['files'][name]
        substitute=self.root/'UNIT-substitute-lock';substitute.write_text('UNIT wrong lock')
        row.update(physical=str(substitute),sha256=artifact(substitute)['sha256'],size=substitute.stat().st_size)
        from artifacts import InvalidEvidence
        with self.assertRaises(InvalidEvidence):self.run_aggregate()
        self.assertEqual(self.e.f.invocations,[])
