from ._recheck_test_support import (
    ADMISSION, AdmissionTestSupport, Path, ROOT,
    json, mock, tempfile,
)


class FailureFinalizationTests(AdmissionTestSupport):
    def test_code_authority_is_verified_when_image_build_fails_before_docker_stages(self):
        with mock.patch.dict('os.environ', GITHUB_ACTIONS='false'), tempfile.TemporaryDirectory() as directory:
            authority = mock.MagicMock()
            with mock.patch.object(ADMISSION, 'CodeAuthority', return_value=authority) as code_authority:
                with mock.patch.object(ADMISSION, 'build_image', side_effect=RuntimeError('unit image refusal')):
                    with self.assertRaisesRegex(RuntimeError, 'unit image refusal'):
                        ADMISSION.execute(ROOT, Path(directory) / 'output')
            code_authority.assert_called_once()
            authority.verify.assert_called_once()

    def test_image_failure_still_writes_matching_source_after_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            before = ADMISSION.snapshot(ROOT)
            output = Path(directory) / 'output'
            with mock.patch.object(ADMISSION, 'snapshot', side_effect=(before, before)):
                with mock.patch.object(ADMISSION, 'CodeAuthority', return_value=mock.MagicMock()):
                    with mock.patch.object(ADMISSION, 'bind_code_origin'):
                        with mock.patch.object(ADMISSION, 'build_image', side_effect=RuntimeError('primary image failure')):
                            with self.assertRaisesRegex(RuntimeError, 'primary image failure'):
                                ADMISSION.execute(ROOT, output)
            self.assertEqual(json.loads((output / 'source-after.json').read_text()), before)
            self.assertEqual(json.loads((output / 'finalization.json').read_text())['errors'], [])

    def test_source_drift_is_recorded_without_masking_primary_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            before = ADMISSION.snapshot(ROOT)
            after = dict(before)
            after['Cargo.lock'] = 'f' * 64
            output = Path(directory) / 'output'
            with mock.patch.object(ADMISSION, 'snapshot', side_effect=(before, after)):
                with mock.patch.object(ADMISSION, 'CodeAuthority', return_value=mock.MagicMock()):
                    with mock.patch.object(ADMISSION, 'bind_code_origin'):
                        with mock.patch.object(ADMISSION, 'build_image', side_effect=RuntimeError('primary image failure')):
                            with self.assertRaisesRegex(RuntimeError, 'primary image failure'):
                                ADMISSION.execute(ROOT, output)
            errors = json.loads((output / 'finalization.json').read_text())['errors']
            self.assertEqual(errors[0]['step'], 'source-after')
            self.assertIn('source/locks changed', errors[0]['message'])
            self.assertEqual(json.loads((output / 'source-after.json').read_text()), after)

    def test_unavailable_after_snapshot_writes_error_receipt_and_keeps_primary_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            before = ADMISSION.snapshot(ROOT)
            output = Path(directory) / 'output'
            with mock.patch.object(ADMISSION, 'snapshot', side_effect=(before, RuntimeError('all seven locks required'))):
                with mock.patch.object(ADMISSION, 'CodeAuthority', return_value=mock.MagicMock()):
                    with mock.patch.object(ADMISSION, 'bind_code_origin'):
                        with mock.patch.object(ADMISSION, 'build_image', side_effect=RuntimeError('primary image failure')):
                            with self.assertRaisesRegex(RuntimeError, 'primary image failure'):
                                ADMISSION.execute(ROOT, output)
            receipt = json.loads((output / 'source-after-error.json').read_text())
            self.assertEqual(receipt['message'], 'all seven locks required')
            self.assertFalse((output / 'source-after.json').exists())

    @mock.patch.dict('os.environ', KCU_TRUSTED_LOCAL_CACHE='0')
    def test_secondary_finalization_failures_do_not_mask_primary_stage_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            before = ADMISSION.snapshot(ROOT)
            output = Path(directory) / 'output'
            authority = mock.MagicMock()
            authority.verify.side_effect = RuntimeError('secondary authority failure')
            with mock.patch.object(ADMISSION, 'snapshot', side_effect=(before, before)):
                with mock.patch.object(ADMISSION, 'CodeAuthority', return_value=authority):
                    with mock.patch.object(ADMISSION, 'bind_code_origin'):
                        with mock.patch.object(ADMISSION, 'build_image', return_value=('sha256:image-a', output / 'image-receipt.json')):
                            with mock.patch.object(ADMISSION, 'run', side_effect=RuntimeError('primary stage failure')):
                                with mock.patch.object(ADMISSION, 'remove_target_volume', side_effect=RuntimeError('secondary cleanup failure')):
                                    with self.assertRaisesRegex(RuntimeError, 'primary stage failure'):
                                        ADMISSION.execute(ROOT, output)
            errors = json.loads((output / 'finalization.json').read_text())['errors']
            self.assertEqual([row['step'] for row in errors], ['authority-verify', 'target-cleanup'])
            self.assertFalse((output / 'admission.json').exists())

    def test_artifact_mapping_rejects_prefix_escape_and_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(Exception, 'escapes artifacts'):
                ADMISSION.artifact_file(root, '/outside/object')
            objects = root / 'objects'
            objects.mkdir()
            (root / 'outside').mkdir()
            (objects / 'link').symlink_to(root / 'outside', target_is_directory=True)
            with self.assertRaisesRegex(Exception, 'symlinked'):
                ADMISSION.artifact_file(root, '/artifacts/objects/link/object')

    def test_output_must_be_new_direct_recheck_artifact(self):
        parent = ROOT / 'tmp/verification/recheck-admission'
        tag = 'unit-output-never-created'
        self.assertEqual(ADMISSION.admission_output(ROOT, None, tag), parent / tag)
        with self.assertRaisesRegex(Exception, 'new direct artifact'):
            ADMISSION.admission_output(ROOT, ROOT / 'Cargo.toml', tag)
