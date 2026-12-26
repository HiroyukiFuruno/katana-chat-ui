from ._recheck_test_support import (
    ADMISSION, AdmissionTestSupport, Path, ROOT,
    known_ci_environment, mock, os, tempfile,
)


class CiContextTests(AdmissionTestSupport):
    def test_known_macos_ci_context_handoffs_without_local_controller(self):
        with mock.patch.dict(os.environ, known_ci_environment(), clear=True):
            with mock.patch.object(ADMISSION, 'execute', side_effect=AssertionError('local controller started')):
                self.assertEqual(ADMISSION.main(['--source', str(ROOT)]), 0)
            handoff = ADMISSION.ci_handoff(ROOT)
        self.assertEqual(handoff['local_preflight'], False)

    def test_known_preflight_macos_ci_context_handoffs_without_local_controller(self):
        environment = known_ci_environment(
            GITHUB_WORKFLOW='release-preflight',
            GITHUB_WORKFLOW_REF='yukiyukiyukihiro/katana-chat-ui/.github/workflows/release-preflight.yml@refs/heads/main',
            GITHUB_JOB='release-preflight-macos',
            GITHUB_EVENT_NAME='pull_request',
        )
        with mock.patch.dict(os.environ, environment, clear=True):
            with mock.patch.object(ADMISSION, 'execute', side_effect=AssertionError('local controller started')):
                self.assertEqual(ADMISSION.main(['--source', str(ROOT)]), 0)

    def test_known_linux_ci_context_reaches_controller_without_handoff(self):
        contexts = (
            known_ci_environment(GITHUB_JOB='release-verify-native-linux-aarch64'),
            known_ci_environment(
                GITHUB_WORKFLOW='release-preflight',
                GITHUB_WORKFLOW_REF='yukiyukiyukihiro/katana-chat-ui/.github/workflows/release-preflight.yml@refs/heads/main',
                GITHUB_JOB='release-preflight-native-linux-aarch64',
                GITHUB_EVENT_NAME='pull_request',
            ),
        )
        for environment in contexts:
            with self.subTest(job=environment['GITHUB_JOB']), tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / 'output'
                controller = mock.Mock(return_value={'controller': True})
                with mock.patch.dict(os.environ, environment, clear=True):
                    with mock.patch.object(ADMISSION, 'admission_output', return_value=output):
                        with mock.patch.object(ADMISSION, 'execute', controller):
                            self.assertEqual(ADMISSION.main(['--source', str(ROOT)]), 0)
                controller.assert_called_once_with(ROOT, output, None, None)

    def test_unknown_ci_job_is_rejected_before_controller(self):
        environment = known_ci_environment(GITHUB_JOB='unrelated-ci-job')
        with mock.patch.dict(os.environ, environment, clear=True):
            with mock.patch.object(ADMISSION, 'execute', side_effect=AssertionError('local controller started')):
                with self.assertRaisesRegex(Exception, 'handoff job/workflow is unknown'):
                    ADMISSION.main(['--source', str(ROOT)])

    def test_incomplete_ci_context_is_rejected_before_controller(self):
        environment = known_ci_environment()
        del environment['GITHUB_WORKFLOW_REF']
        with mock.patch.dict(os.environ, environment, clear=True):
            with mock.patch.object(ADMISSION, 'execute', side_effect=AssertionError('local controller started')):
                with self.assertRaisesRegex(Exception, 'workflow ref differs'):
                    ADMISSION.main(['--source', str(ROOT)])
