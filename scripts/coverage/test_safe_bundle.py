"""UNIT safe ZIP tests; all files and malicious archives stay inside TMPDIR."""
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from common import InvalidEvidence
from safe_bundle import restore_bundle,Limits
from unit_bundle_fixture import CONTEXT,make_bundle


class SafeBundleTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.addCleanup(self.directory.cleanup)
        self.root=Path(self.directory.name);self.allowed=self.root/'restored';self.allowed.mkdir()
        self.sequence=0

    def restore(self,data,manifest_sha,**kwargs):
        self.sequence+=1;archive=self.root/('input'+str(self.sequence)+'.zip');archive.write_bytes(data)
        return restore_bundle(archive,hashlib.sha256(data).hexdigest(),manifest_sha,
            kwargs.pop('context',CONTEXT),self.allowed/('stage'+str(self.sequence)),self.allowed,**kwargs)

    def test_regular_bytes_and_executable_modes_preserved_without_json_rewrite(self):
        data,digest,manifest=make_bundle();result=self.restore(data,digest)
        self.assertFalse(result['formal_admission'])
        for record in manifest['files']:
            restored=Path(result['files'][record['canonical']]['physical'])
            self.assertEqual(hashlib.sha256(restored.read_bytes()).hexdigest(),record['sha256'])
            self.assertEqual(stat.S_IMODE(restored.stat().st_mode),0o755 if record['mode']=='100755' else 0o644)
        self.assertEqual(Path(result['files']['/canonical/workspace/source.json']['physical']).read_bytes(),b'{"UNIT": true}\n')

    def test_traversal_absolute_drive_backslash_and_unicode_aliases_rejected(self):
        for name in ('../outside','/outside','C:/outside','payload/../outside','payload\\outside',
                     'payload/./x','payload//x','payload/x.','payload/x ','payloade\u0301/x'):
            with self.subTest(name=name):
                data,digest,_=make_bundle(extras=[(name,b'UNIT')])
                with self.assertRaises(InvalidEvidence):self.restore(data,digest)
        self.assertFalse((self.root/'outside').exists())

    def test_duplicate_case_alias_and_file_directory_collision_rejected(self):
        for name in ('bundle.json','BUNDLE.JSON','payload/00000000','payload'):
            with self.subTest(name=name):
                data,digest,_=make_bundle(extras=[(name,b'UNIT')])
                with self.assertRaises(InvalidEvidence):self.restore(data,digest)

    def test_symlink_fifo_setuid_and_unexpected_directory_rejected(self):
        for kind,permission,name in ((stat.S_IFLNK,0o777,'link'),(stat.S_IFIFO,0o600,'fifo'),
                                     (stat.S_IFREG,stat.S_ISUID|0o755,'setuid'),(stat.S_IFDIR,0o755,'other/')):
            info=zipfile.ZipInfo(name);info.create_system=3;info.external_attr=(kind|permission)<<16
            data,digest,_=make_bundle(extras=[(info,b'outside' if kind==stat.S_IFLNK else b'')])
            with self.subTest(kind=kind),self.assertRaises(InvalidEvidence):self.restore(data,digest)

    def test_archive_expansion_member_manifest_ratio_and_file_limits_rejected(self):
        data,digest,manifest=make_bundle(payloads=[('/canonical/large',b'A'*5000,'100644')])
        for limits in (replace(Limits(),archive=10),replace(Limits(),expanded=100),
                       replace(Limits(),members=1),replace(Limits(),manifest=10),replace(Limits(),file=1000)):
            with self.subTest(limits=limits),self.assertRaises(InvalidEvidence):self.restore(data,digest,limits=limits)
        data,digest,_=make_bundle(payloads=[('/canonical/large',b'A'*5000,'100644')],compression=zipfile.ZIP_DEFLATED)
        with self.assertRaises(InvalidEvidence):self.restore(data,digest,limits=replace(Limits(),ratio=2))

    def test_wrong_manifest_source_repo_head_run_attempt_and_payload_digest_rejected(self):
        for key,value in (('repository','other/repo'),('candidate_head','b'*40),('run_id',41),
                          ('run_attempt',2),('source_snapshot_sha256','0'*64),('producer','native')):
            data,digest,_=make_bundle(mutate=lambda m:m['context'].update({key:value}))
            with self.subTest(key=key),self.assertRaises(InvalidEvidence):self.restore(data,digest)
        for mutate in (lambda m:m['files'][1].update(sha256='0'*64),
                       lambda m:m['files'][0].update(mode='120000'),
                       lambda m:m['files'][1].update(canonical=m['files'][0]['canonical'])):
            data,digest,_=make_bundle(mutate=mutate)
            with self.assertRaises(InvalidEvidence):self.restore(data,digest)
        data,digest,_=make_bundle()
        with self.assertRaises(InvalidEvidence):self.restore(data,'0'*64)

    def test_crc_corruption_and_encrypted_flags_rejected(self):
        data,digest,_=make_bundle();bad=bytearray(data)
        index=data.index(b'UNIT not executable code');bad[index]^=1
        with self.assertRaises((InvalidEvidence,zipfile.BadZipFile)):self.restore(bytes(bad),digest)
        bad=bytearray(data);offset=data.index(b'PK\x01\x02')+8;bad[offset]|=1
        with self.assertRaises(InvalidEvidence):self.restore(bytes(bad),digest)

    def test_parent_symlink_existing_destination_and_input_overlap_refused(self):
        data,digest,_=make_bundle();source=self.root/'input.zip';source.write_bytes(data)
        link=self.allowed/'link';link.symlink_to(self.root,target_is_directory=True)
        for out in (link/'escape',self.allowed,self.allowed/'..'/'outside',source):
            with self.subTest(out=out),self.assertRaises(InvalidEvidence):
                restore_bundle(source,hashlib.sha256(data).hexdigest(),digest,CONTEXT,out,self.allowed)
        self.assertFalse((self.root/'escape').exists())

    def test_archive_replaced_after_validation_refused_without_success_result(self):
        data,digest,_=make_bundle();source=self.root/'input.zip';source.write_bytes(data)
        original=zipfile.ZipFile.open;changed=False
        def swap(archive,name,*args,**kwargs):
            nonlocal changed
            if getattr(name,'filename','').startswith('payload/') and not changed:
                source.rename(self.root/'old.zip');source.write_bytes(data);changed=True
            return original(archive,name,*args,**kwargs)
        with patch.object(zipfile.ZipFile,'open',swap),self.assertRaises(InvalidEvidence):
            restore_bundle(source,hashlib.sha256(data).hexdigest(),digest,CONTEXT,self.allowed/'stage',self.allowed)
        self.assertTrue(changed)

    def test_nul_truncated_name_and_boolean_attempt_context_rejected(self):
        import io
        data,digest,manifest=make_bundle()
        source=zipfile.ZipFile(io.BytesIO(data));output=io.BytesIO()
        with source,zipfile.ZipFile(output,'w') as target:
            for item in source.infolist():
                name='bundle.jsonx' if item.filename=='bundle.json' else item.filename
                target.writestr(name,source.read(item))
        crafted=output.getvalue().replace(b'bundle.jsonx',b'bundle.json\x00')
        with self.assertRaises(InvalidEvidence):self.restore(crafted,digest)
        data,digest,_=make_bundle(mutate=lambda value:value['context'].update(run_attempt=True))
        with self.assertRaises(InvalidEvidence):self.restore(data,digest)

    def test_existing_staging_files_and_index_cannot_change_mode_or_content(self):
        from safe_bundle import verify_staging
        data,digest,_=make_bundle();result=self.restore(data,digest)
        output=Path(result['files']['/canonical/toolchain/tool']['physical']).parents[1]
        recovered=verify_staging(output,digest,CONTEXT,hashlib.sha256(data).hexdigest())
        self.assertEqual(recovered,result)
        tool=Path(result['files']['/canonical/toolchain/tool']['physical']);tool.chmod(0o644)
        with self.assertRaises(InvalidEvidence):verify_staging(output,digest,CONTEXT,hashlib.sha256(data).hexdigest())
        tool.chmod(0o755);extra=output/'payload/extra';extra.write_bytes(b'UNIT extra')
        with self.assertRaises(InvalidEvidence):verify_staging(output,digest,CONTEXT,hashlib.sha256(data).hexdigest())
