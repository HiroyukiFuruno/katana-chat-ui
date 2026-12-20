"""UNIT outer rehash must not authorize a different Docker execution recipe."""
from pathlib import Path
import tempfile
import unittest
from artifacts import InvalidEvidence
from unit_canonical_fixture import UnitFixture
import test_native_roles


class ExactDockerRecipeTests(unittest.TestCase):
    validate=test_native_roles.NativeFourRoleTests.validate
    mutate=test_native_roles.NativeFourRoleTests.mutate

    def reject(self,stage,change):
        with tempfile.TemporaryDirectory() as directory:
            self.f=UnitFixture(Path(directory),False)
            self.validate()
            self.mutate('container-'+stage+'.log.result.json',lambda record:change(record['argv']))
            with self.assertRaises(InvalidEvidence):self.validate()

    def test_offline_stages_reject_bridge_and_fetch_rejects_unreviewed_network(self):
        for stage in ('build','probe','export','focus'):
            with self.subTest(stage=stage):self.reject(stage,lambda argv:argv.__setitem__(argv.index('--network')+1,'bridge'))
        self.reject('fetch',lambda argv:argv.__setitem__(argv.index('--network')+1,'host'))

    def test_focus_rejects_mutable_or_extra_mount(self):
        def writable(argv):
            index=next(i for i,v in enumerate(argv) if v.endswith('dst=/workspace,readonly'));argv[index]=argv[index].removesuffix(',readonly')
        self.reject('focus',writable)
        self.reject('focus',lambda argv:argv.__setitem__(slice(2,2),['--mount','type=bind,src=/evil,dst=/extra']))

    def test_focus_rejects_missing_readonly_user_or_changed_pull(self):
        self.reject('focus',lambda argv:argv.remove('--read-only'))
        self.reject('focus',lambda argv:argv.__setitem__(argv.index('--user')+1,'0'))
        self.reject('focus',lambda argv:argv.__setitem__(argv.index('--pull')+1,'always'))

    def test_focus_cannot_keep_env_but_replace_abi_and_sealed_wrapper(self):
        self.reject('focus',lambda argv:argv.__setitem__(-1,'true'))

    def test_duplicate_options_and_stage_swapping_are_rejected(self):
        self.reject('build',lambda argv:argv.__setitem__(slice(2,2),['--network','none']))
        self.reject('build',lambda argv:argv.__setitem__(-1,'/workspace/scripts/coverage/native/probe.py'))

    def test_resource_limits_and_explicit_stage_uid_cannot_be_changed(self):
        for stage in ('fetch','build','probe','focus','export'):
            for flag,value in (('--cpus','99'),('--memory','99g'),('--pids-limit','99999'),('--user','0')):
                with self.subTest(stage=stage,flag=flag):
                    self.reject(stage,lambda argv,flag=flag,value=value:argv.__setitem__(argv.index(flag)+1,value))
