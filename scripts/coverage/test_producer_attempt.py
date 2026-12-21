"""UNIT-only binding of a rerun producer job to its original attempt."""
from copy import deepcopy
import unittest

from artifacts import InvalidEvidence
from chain_artifacts import discover, metadata, unchanged
from chain_context import PREFIX, producer_attempt
from unit_common_chain import PrimaryFixture


class ProducerAttemptFixture(PrimaryFixture):
    def __init__(self):
        super().__init__()
        self.context = dict(self.context, run_attempt=2)
        self.old_jobs = []
        for job in self.jobs:
            old = deepcopy(job)
            old.update(id=job['id'] + 1000, run_attempt=1,
                       created_at='2026-11-20T00:00:00Z',
                       completed_at='2026-11-20T00:00:09Z', runner_id=17)
            self.old_jobs.append(old)

    def jobs_page(self, endpoint, page):
        if '/attempts/1/' in endpoint:
            rows = self.old_jobs
        elif '/attempts/2/' in endpoint:
            rows = self.jobs
        else:
            rows = []
        return {'total_count': len(rows), 'jobs': deepcopy(rows) if page == 1 else []}


class ProducerAttemptTests(unittest.TestCase):
    def setUp(self):
        self.fixture = ProducerAttemptFixture()
        self.new_job = deepcopy(next(job for job in self.fixture.jobs
                                     if job['name'] == 'native'))
        self.new_job.update(id=9001, created_at='2026-11-20T00:00:20Z',
                            runner_id=17, run_attempt=2)

    def test_new_successful_jobs_bind_to_same_role_old_attempt(self):
        for role in ('mac-workspace-all-features', 'native'):
            job = deepcopy(next(item for item in self.fixture.jobs if item['name'] == role))
            job.update(id=9001, created_at='2026-11-20T00:00:20Z',
                       runner_id=17, run_attempt=2)
            self.assertEqual(producer_attempt(self.fixture, self.fixture.context, role, job), 1)

    def test_old_attempt_artifact_is_used_by_all_chain_artifact_operations(self):
        fixture = self.fixture
        context = fixture.context
        row = next(item for item in fixture.artifacts if item['name'].startswith('native-'))
        row['name'] = row['name'].replace('attempt-2', 'attempt-1')
        current = next(job for job in fixture.jobs if job['name']=='native')
        current.update(self.new_job)
        binding = metadata(fixture, context, 'native', row['id'], 'd' * 64, 'e' * 64, 'f' * 64)
        self.assertEqual(binding['context']['run_attempt'], 1)
        self.assertEqual(discover(fixture, context, 'native', 'f' * 64, 'e' * 64), binding)
        unchanged(fixture, context, 'native', binding)
        current['created_at'] = current['started_at']
        with self.assertRaises(InvalidEvidence):
            unchanged(fixture, context, 'native', binding)

    def test_old_failure_or_missing_steps_rejected(self):
        for change in [{'conclusion':'failure'}, {'steps':[]}, {'runner_id':18}, {'run_attempt':2}]:
            fixture=ProducerAttemptFixture()
            old=next(job for job in fixture.old_jobs if job['name']=='native')
            old.update(change)
            with self.subTest(change=change), self.assertRaises(InvalidEvidence):
                producer_attempt(fixture,fixture.context,'native',self.new_job)

    def test_mismatched_rerun_metadata_never_falls_back_to_old_artifact(self):
        fixture = self.fixture
        cases = (
            {'created_at': '2026-11-20T00:00:09Z'},
            {'runner_id': 18},
            {'head_sha': 'c' * 40},
            {'steps': [dict(self.new_job['steps'][0], conclusion='failure')]},
        )
        for change in cases:
            job = deepcopy(self.new_job)
            job.update(change)
            with self.subTest(change=change), self.assertRaises(InvalidEvidence):
                producer_attempt(fixture, fixture.context, 'native', job)

    def test_missing_or_fake_old_attempt_is_rejected(self):
        fixture = self.fixture
        fixture.old_jobs = [job for job in fixture.old_jobs if job['name'] != 'native']
        with self.assertRaises(InvalidEvidence):
            producer_attempt(fixture, fixture.context, 'native', self.new_job)
        fixture.old_jobs = deepcopy(ProducerAttemptFixture().old_jobs)
        fake = deepcopy(self.new_job)
        fake['created_at'] = '2026-11-20T00:00:08Z'
        with self.assertRaises(InvalidEvidence):
            producer_attempt(fixture, fixture.context, 'native', fake)


if __name__ == '__main__':
    unittest.main()
