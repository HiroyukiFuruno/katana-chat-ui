"""Test upload completion against the runner clock and exact archive identity."""
import json
import subprocess
import unittest
from unittest.mock import patch

from scripts.coverage.confirm_upload import confirm, confirmed_at


class CoverageUploadTests(unittest.TestCase):
    def setUp(self):
        self.env = dict(GITHUB_RUN_ID='15', ARTIFACT_ID='22', ARTIFACT_SHA='a' * 64,
                        ARTIFACT_NAME='bundle', GITHUB_REPOSITORY='example/repo')
        self.record = dict(id=22, expired=False, workflow_run={'id': 15}, name='bundle',
                           digest='sha256:' + 'a' * 64, created_at='2026-12-20T11:55:27Z',
                           updated_at='2026-12-20T11:55:27Z')

    def test_wrong_or_expired_record_is_refused(self):
        for change in (dict(expired=True), dict(id=21), dict(workflow_run={'id': 16}),
                       dict(name='other'), dict(digest='sha256:' + 'b' * 64),
                       dict(updated_at='2026-12-20T11:55:26Z')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                confirmed_at(dict(self.record, **change), self.env)

    def test_uploaded_record_becomes_visible_within_original_budget(self):
        missing = subprocess.CalledProcessError(1, ['gh'], stderr=b'gh: Not Found (HTTP 404)\n')
        with (patch('scripts.coverage.confirm_upload.subprocess.check_output') as fetch,
              patch('scripts.coverage.confirm_upload.time.sleep') as sleep,
              patch('scripts.coverage.confirm_upload.time.time', return_value=confirmed_at(self.record, self.env)),
              patch('scripts.coverage.confirm_upload.time.monotonic', return_value=0)):
            fetch.side_effect = [missing, json.dumps(self.record)]
            confirm(self.env)
            sleep.assert_called_once()
            self.assertEqual(fetch.call_count, 2)
            for call in fetch.call_args_list:
                self.assertEqual(call.args[0], ['gh', 'api', 'repos/example/repo/actions/artifacts/22'])
                self.assertLessEqual(call.kwargs['timeout'], 30)

    def test_no_retry_on_denial_or_invalid_metadata(self):
        denied = subprocess.CalledProcessError(1, ['gh'], stderr=b'gh: Forbidden (HTTP 403)')
        with (patch('scripts.coverage.confirm_upload.subprocess.check_output') as fetch,
              patch('scripts.coverage.confirm_upload.time.sleep') as sleep):
            fetch.side_effect = [denied, json.dumps(dict(self.record, id=23)), '{']
            with self.assertRaises(subprocess.CalledProcessError):
                confirm(self.env)
            with self.assertRaisesRegex(ValueError, 'identity'):
                confirm(self.env)
            with self.assertRaises(json.JSONDecodeError):
                confirm(self.env)
            sleep.assert_not_called()

    def test_permanent_missing_record_stops_after_six_requests(self):
        missing = subprocess.CalledProcessError(1, ['gh'], stderr=b'gh: Not Found (HTTP 404)')
        with (patch('scripts.coverage.confirm_upload.subprocess.check_output', side_effect=missing) as fetch,
              patch('scripts.coverage.confirm_upload.time.sleep') as sleep):
            with self.assertRaises(subprocess.CalledProcessError):
                confirm(self.env)
            self.assertEqual(fetch.call_count, 6)
            self.assertEqual([call.args[0] for call in sleep.call_args_list], [0.5, 1, 2, 4, 8])

    def test_mismatched_digest_after_retry_is_refused(self):
        missing = subprocess.CalledProcessError(1, ['gh'], stderr=b'gh: Not Found (HTTP 404)')
        with (patch('scripts.coverage.confirm_upload.subprocess.check_output') as fetch,
              patch('scripts.coverage.confirm_upload.time.sleep') as sleep):
            fetch.side_effect = [missing, json.dumps(dict(self.record, digest='sha256:' + 'b' * 64))]
            with self.assertRaisesRegex(ValueError, 'identity'):
                confirm(self.env)
            sleep.assert_called_once_with(0.5)

    def test_missing_record_stops_at_deadline(self):
        missing = subprocess.CalledProcessError(1, ['gh'], stderr=b'gh: Not Found (HTTP 404)')
        with (patch('scripts.coverage.confirm_upload.subprocess.check_output', side_effect=missing) as fetch,
              patch('scripts.coverage.confirm_upload.time.sleep') as sleep,
              patch('scripts.coverage.confirm_upload.time.monotonic', side_effect=[0, 0, 30])):
            with self.assertRaises(subprocess.CalledProcessError):
                confirm(self.env)
            fetch.assert_called_once()
            sleep.assert_not_called()

    def test_upload_waits_only_for_confirmed_timestamp(self):
        with (patch('scripts.coverage.confirm_upload.subprocess.check_output') as fetch,
              patch('scripts.coverage.confirm_upload.time.sleep') as sleep,
              patch('scripts.coverage.confirm_upload.time.time') as clock):
            fetch.return_value = json.dumps(self.record)
            stored = confirmed_at(self.record, self.env)
            clock.side_effect = [stored - 1, stored, stored + 1, stored - 60]
            confirm(self.env)
            confirm(self.env)
            sleep.assert_called_once_with(1)
            with self.assertRaisesRegex(ValueError, 'deadline'):
                confirm(self.env)
