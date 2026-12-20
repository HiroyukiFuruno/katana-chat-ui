"""Test upload completion against the runner clock and exact archive identity."""
import json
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
