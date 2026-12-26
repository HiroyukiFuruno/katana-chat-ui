"""UNIT producer -> primary metadata -> bounded fetch -> safe staging pipeline."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from common import InvalidEvidence,artifact
from safe_bundle import CONTEXT_FIELDS
from unit_bundle_fixture import CONTEXT,make_bundle
from unit_transport_fixture import StrictUnitGitHub,PREFIX,HEAD,PINS
from transport_fetch import fetch
from restore_review import merged_files,verify_root_documents
from package_bundle import stage_catalog
from io_paths import CanonicalIO


class TransportPipelineTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.addCleanup(self.directory.cleanup)
        self.root=Path(self.directory.name);self.client=StrictUnitGitHub()
        self.archives={};payload=self.client.payload()
        for record in payload['producers']:
            context=dict(CONTEXT,producer=record['producer'],job_key=record['producer'],run_id=record['run_id'])
            data,digest,_=make_bundle(context)
            self.archives[record['artifact_id']]=data
            record.update(archive_sha256=hashlib.sha256(data).hexdigest(),bundle_manifest_sha256=digest)
            self.client.data[PREFIX+'/actions/artifacts/'+str(record['artifact_id'])].update(
                digest='sha256:'+record['archive_sha256'],size_in_bytes=len(data))
        self.client.set_payload(payload)
        self.output=self.root/'tmp/coverage-required/transport/unit'

    def download(self,client,aid,destination,expected,**kwargs):
        data=self.archives[aid];self.assertEqual(hashlib.sha256(data).hexdigest(),expected);destination.write_bytes(data)

    def test_primary_bound_producers_fetch_and_restore_preserve_bytes(self):
        with patch('transport_fetch.download_archive',side_effect=self.download):
            binding=fetch(self.client,8,HEAD,self.output,self.root)
        self.assertTrue(binding['attempt_correlations_verified']);self.assertFalse(binding['formal_admission'])
        self.assertFalse(binding['artifact_attempt_binding_complete'])
        restored=json.loads((self.output/'restored.json').read_text())
        files=merged_files(restored,self.output)
        self.assertEqual(Path(files['/canonical/workspace/source.json']['physical']).read_bytes(),b'{"UNIT": true}\n')
        with self.assertRaisesRegex(InvalidEvidence,'receipt not delivered'):
            verify_root_documents(restored,PINS,self.output,HEAD,7)
        from transport_restore import prepare
        with self.assertRaisesRegex(InvalidEvidence,'receipt not delivered'):
            prepare(self.client,8,HEAD,self.output,self.root)
        self.assertFalse((self.output/'review-inputs.json').exists())

    def test_wrong_archive_size_or_context_fails_no_success_binding(self):
        record=self.client.payload()['producers'][0]
        self.client.data[PREFIX+'/actions/artifacts/'+str(record['artifact_id'])]['size_in_bytes']+=1
        with patch('transport_fetch.download_archive',side_effect=self.download),self.assertRaises(InvalidEvidence):
            fetch(self.client,8,HEAD,self.output,self.root)
        self.assertFalse((self.output/'binding.json').exists())

    def test_zip_repo_head_attempt_mismatch_is_not_repaired_by_repinning_archive(self):
        payload=self.client.payload();record=payload['producers'][0]
        wrong=dict(CONTEXT,run_attempt=2)
        data,digest,_=make_bundle(wrong);self.archives[record['artifact_id']]=data
        record.update(archive_sha256=hashlib.sha256(data).hexdigest(),bundle_manifest_sha256=digest)
        self.client.set_payload(payload)
        self.client.data[PREFIX+'/actions/artifacts/'+str(record['artifact_id'])].update(
            digest='sha256:'+record['archive_sha256'],size_in_bytes=len(data))
        with patch('transport_fetch.download_archive',side_effect=self.download),self.assertRaises(InvalidEvidence):
            fetch(self.client,8,HEAD,self.output,self.root)
        self.assertFalse((self.output/'binding.json').exists())

    def test_root_receipt_handoff_changes_after_restore_are_rejected(self):
        from safe_bundle import restore_bundle
        def changed(*args,**kwargs):
            result=restore_bundle(*args,**kwargs)
            self.client.data[PREFIX+'/issues/comments/8']['body']+=' '
            return result
        with patch('transport_fetch.download_archive',side_effect=self.download), \
             patch('transport_fetch.restore_bundle',side_effect=changed),self.assertRaises(InvalidEvidence):
            fetch(self.client,8,HEAD,self.output,self.root)
        self.assertFalse((self.output/'binding.json').exists())

    def test_packaging_is_byte_preserving_and_mode_checked_without_self_approval(self):
        physical=self.root/'physical';physical.mkdir();source=physical/'source.json';source.write_bytes(b'{"UNIT": true}\n')
        tool=physical/'tool';tool.write_bytes(b'UNIT tool');tool.chmod(0o755)
        io=CanonicalIO(['/canonical'],{'/canonical':str(physical)})
        catalog=[dict(artifact(source),path='/canonical/source.json',mode='100644'),
                 dict(artifact(tool),path='/canonical/tool',mode='100755')]
        out=self.root/'bundle';result=stage_catalog(catalog,CONTEXT,out,self.root,io=io)
        self.assertFalse(result['formal_admission'])
        self.assertEqual((out/'payload/00000000').read_bytes(),source.read_bytes())
        self.assertEqual((out/'payload/00000001').read_bytes(),tool.read_bytes())
        catalog[1]['mode']='100644'
        with self.assertRaisesRegex(InvalidEvidence,'mode differs'):
            stage_catalog(catalog,CONTEXT,self.root/'bad',self.root,io=io)

    def test_cross_producer_canonical_conflict_rejected_before_binding_saved(self):
        payload=self.client.payload();record=payload['producers'][1]
        context=dict(CONTEXT,producer='native',job_key='native',run_id=record['run_id'])
        data,digest,_=make_bundle(context,payloads=[('/canonical/workspace/source.json',b'{"UNIT": true}\n','100644'),
            ('/canonical/toolchain/tool',b'UNIT conflicting tool','100755')])
        self.archives[record['artifact_id']]=data
        record.update(archive_sha256=hashlib.sha256(data).hexdigest(),bundle_manifest_sha256=digest)
        self.client.set_payload(payload);self.client.data[PREFIX+'/actions/artifacts/'+str(record['artifact_id'])].update(
            digest='sha256:'+record['archive_sha256'],size_in_bytes=len(data))
        with patch('transport_fetch.download_archive',side_effect=self.download),self.assertRaisesRegex(InvalidEvidence,'different producer'):
            fetch(self.client,8,HEAD,self.output,self.root)
        self.assertFalse((self.output/'binding.json').exists())

    def test_all_external_root_pin_documents_must_be_delivered_and_unchanged(self):
        source=b'{"UNIT": true}\n';anchor=b'{"UNIT":"anchor"}';plan=b'{"UNIT":"plan"}'
        refs={name:{'path':'/canonical/review/'+name+'.json','sha256':hashlib.sha256(data).hexdigest()}
              for name,data in [('source_snapshot',source),('anchor',anchor),('plan',plan)]}
        review={'schema':'root-coverage-review-v1','candidate_head':HEAD,'base_head':'b'*40,
            'scope':'workspace/all-features','draft_pr':'https://github.com/yukiyukiyukihiro/katana-chat-ui/pull/7',
            'required_producers':['mac-workspace-all-features','native'],**refs,'reviews':{'anchor':{'path':'/canonical/review/anchor-review.md','sha256':hashlib.sha256(b'UNIT anchor review').hexdigest()},'plan':{'path':'/canonical/review/plan-review.md','sha256':hashlib.sha256(b'UNIT plan review').hexdigest()}}}
        receipt=json.dumps(review).encode()
        pins={name:record['sha256'] for name,record in refs.items()};pins['review_receipt']=hashlib.sha256(receipt).hexdigest()
        payload=self.client.payload();payload['pins']=pins
        bodies=[(refs['source_snapshot']['path'],source,'100644'),(refs['anchor']['path'],anchor,'100644'),
                (refs['plan']['path'],plan,'100644'),('/canonical/review/receipt.json',receipt,'100644'),('/canonical/review/anchor-review.md',b'UNIT anchor review','100644'),('/canonical/review/plan-review.md',b'UNIT plan review','100644')]
        for record in payload['producers']:
            context=dict(CONTEXT,producer=record['producer'],job_key=record['producer'],run_id=record['run_id'])
            data,digest,_=make_bundle(context,payloads=bodies);self.archives[record['artifact_id']]=data
            record.update(archive_sha256=hashlib.sha256(data).hexdigest(),bundle_manifest_sha256=digest)
            self.client.data[PREFIX+'/actions/artifacts/'+str(record['artifact_id'])].update(
                digest='sha256:'+record['archive_sha256'],size_in_bytes=len(data))
        self.client.set_payload(payload)
        with patch('transport_fetch.download_archive',side_effect=self.download):fetch(self.client,8,HEAD,self.output,self.root)
        restored=json.loads((self.output/'restored.json').read_text())
        result=verify_root_documents(restored,pins,self.output,HEAD,7)
        from transport_restore import prepare
        prepared=prepare(self.client,8,HEAD,self.output,self.root)
        self.assertFalse(prepared['formal_admission'])
        original=(self.output/'restored.json').read_text()
        tampered=json.loads(original)
        tampered['native']['files'][refs['plan']['path']]['mode']='100755'
        (self.output/'restored.json').write_text(json.dumps(tampered))
        with self.assertRaises(InvalidEvidence):prepare(self.client,8,HEAD,self.output,self.root)
        (self.output/'restored.json').write_text(original)
        self.assertFalse(result['formal_admission']);self.assertEqual(result['external_pins'],pins)
        with self.assertRaises(InvalidEvidence):verify_root_documents(restored,pins,self.output,HEAD,8)
        with self.assertRaises(InvalidEvidence):verify_root_documents(restored,dict(pins,plan='0'*64),self.output,HEAD,7)
        with self.assertRaises(InvalidEvidence):verify_root_documents(restored,pins,self.output,'b'*40,7)
        file=Path(restored['native']['files'][refs['plan']['path']]['physical']);file.write_bytes(b'UNIT changed')
        with self.assertRaises(InvalidEvidence):verify_root_documents(restored,pins,self.output,HEAD,7)

    def test_producer_catalog_preserves_full_source_members_locks_and_modes(self):
        from unit_canonical_fixture import UnitFixture
        from package_bundle import producer_catalog
        from common import source_modes,save_json,MEMBERS,LOCKS
        from io_paths import IdentityIO
        from github_binding import REPOSITORY
        f=UnitFixture(self.root,False)
        modes=source_modes(f.workspace,f.snapshot)
        save_json(f.origin/'source-modes.json',modes)
        plugin=f.origin/'tools/cargo-llvm-cov';plugin.write_bytes(b'UNIT plugin')
        run={'source_snapshot':f.anchor['source_snapshot'],'source_modes':artifact(f.origin/'source-modes.json'),
             'workspace_metadata':f.anchor['workspace_metadata'],'cargo_llvm_cov_binary':artifact(plugin),'base_head':HEAD}
        (f.origin/'run.json').write_text(json.dumps(run))
        save_json(f.origin/'anchor-candidate-inputs.json',f.anchor)
        catalog,source_sha,base=producer_catalog('mac-workspace-all-features',f.origin,f.workspace,io=IdentityIO())
        paths={record['path'] for record in catalog}
        self.assertTrue(all(str(f.workspace/name) in paths for name in f.snapshot))
        self.assertTrue(all(str(f.workspace/name) in paths for name in LOCKS))
        self.assertTrue(all(str(f.workspace/member/'Cargo.toml') in paths for member in MEMBERS))
        self.assertEqual(source_sha,f.anchor['source_snapshot']['sha256']);self.assertEqual(base,HEAD)
        (f.workspace/'Cargo.lock').write_bytes(b'UNIT changed lock')
        with self.assertRaises(InvalidEvidence):producer_catalog('mac-workspace-all-features',f.origin,f.workspace,io=IdentityIO())
