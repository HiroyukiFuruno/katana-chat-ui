"""UNIT transport boundaries only; no Cargo, Docker, SDK, Git or LLVM execution."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from artifacts import InvalidEvidence
from native_roles import ROLE_NAMES,role_sources,spec
from unit_canonical_fixture import UnitFixture
from unit_native_roles import IMAGE,BASE,DIGEST,cargo_artifact,unit_docker_image
import native_image
from native.focus_stage import prepare_focus,runtime_argv


class NativeExecutionTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name).resolve();self.f=UnitFixture(self.root,False)

    def test_actual_builder_consumes_all_four_cargo_primary_records(self):
        path=Path(__file__).parent/'native/build.py'
        definition=importlib.util.spec_from_file_location('unit_actual_native_builder',path)
        module=importlib.util.module_from_spec(definition);definition.loader.exec_module(module)
        out=self.root/'builder';out.mkdir();calls=[]
        binary_bytes={cargo_artifact(role)['executable']:('UNIT binary '+role).encode() for role in ROLE_NAMES}
        def fake_run(argv,**kwargs):
            calls.append(argv)
            if argv[0]=='readelf':kwargs['stdout'].write('UNIT ELF')
            else:
                role=next((role for role in ROLE_NAMES if role in argv),None)
                if role is None:role=next(role for role in ROLE_NAMES if spec(role)['manifest'] in argv)
                if argv[1]=='metadata':
                    # Storybook and Floem have distinct manifests; focus shares Floem's manifest.
                    targets=[cargo_artifact(r)['target'] for r in ROLE_NAMES if spec(r)['manifest']==spec(role)['manifest']]
                    value={'version':1,'packages':[{'manifest_path':'/workspace/'+spec(role)['manifest'],'targets':targets}]}
                else:value=cargo_artifact(role)
                kwargs['stdout'].write(json.dumps(value)+'\n')
            return subprocess.CompletedProcess(argv,0)
        original_sha=module.sha
        def fake_sha(path):
            return hashlib.sha256(binary_bytes[str(path)]).hexdigest() if str(path) in binary_bytes else original_sha(path)
        def fake_copy(source,destination):Path(destination).write_bytes(binary_bytes[str(source)])
        with patch.object(module,'ROOT',self.f.workspace),patch.object(module,'OUT',out), \
             patch.object(module.subprocess,'run',fake_run),patch.object(module,'sha',fake_sha), \
             patch.object(module.shutil,'copy2',fake_copy):module.main()
        records=json.loads((out/'build-results.json').read_text())
        self.assertEqual([r['role'] for r in records],list(ROLE_NAMES))
        self.assertEqual(len(calls),12)
        for record in records:
            self.assertEqual(set(record['source_files']),set(role_sources(record['role'])))
            self.assertEqual(record['binary_sha256'],fake_sha(Path(record['binary'])))
        self.assertEqual((out/'focus-binary/native_focus_contract').read_bytes(),binary_bytes[cargo_artifact(ROLE_NAMES[-1])['executable']])

    def test_primary_image_builder_uses_repo_digest_and_resolved_id(self):
        staging=self.root/'stage';staging.mkdir()
        with patch.object(native_image.subprocess,'run',unit_docker_image):
            image,receipt=native_image.build_image(self.f.workspace,staging,self.f.plan['source_snapshot'])
        value=json.loads(receipt.read_text());self.assertEqual(image,IMAGE)
        self.assertEqual(value['commands'][3]['argv'],['docker','image','inspect',IMAGE])
        self.assertIn('NATIVE_BASE_IMAGE='+DIGEST,value['commands'][2]['argv'])
        self.assertNotIn('--tag',value['commands'][2]['argv'])

    def test_primary_image_builder_refuses_missing_digest_or_wrong_architecture(self):
        for mode in ('digest','architecture'):
            staging=self.root/mode;staging.mkdir()
            def fake(argv,**kwargs):
                if argv[:3]==['docker','image','inspect'] and argv[3]=='rust:1.100.1-bookworm':
                    row={'Id':BASE,'Os':'linux','Architecture':'amd64' if mode=='architecture' else 'arm64',
                        'RepoTags':['rust:1.100.1-bookworm'],'RepoDigests':[] if mode=='digest' else [DIGEST]}
                    kwargs['stdout'].write(json.dumps([row]).encode());return subprocess.CompletedProcess(argv,0)
                return unit_docker_image(argv,**kwargs)
            with self.subTest(mode=mode),patch.object(native_image.subprocess,'run',fake),self.assertRaises(InvalidEvidence):
                native_image.build_image(self.f.workspace,staging,self.f.plan['source_snapshot'])

    def test_focus_runtime_has_only_readonly_binary_and_explicit_empty_environment(self):
        argv=runtime_argv(IMAGE,self.root/'out',self.f.workspace,self.root/'snapshot','a'*64,'b'*64)
        mounts=[argv[i+1] for i,v in enumerate(argv) if v=='--mount']
        self.assertEqual(len(mounts),4)
        self.assertEqual(mounts[1:3],[
            f'type=bind,src={self.root}/out,dst=/artifacts',
            f'type=bind,src={self.root}/out/native-profiles,dst=/published-profiles'])
        self.assertIn('/artifacts/native-profiles:rw,noexec,nodev,nosuid,uid=10002,gid=10002,size=32m',argv)
        self.assertTrue(mounts[0].endswith('dst=/workspace,readonly'))
        self.assertTrue(mounts[-1].endswith('dst=/cov-target/aarch64-unknown-linux-gnu/release/examples,readonly'))
        self.assertFalse(any('dst=/cov-cargo' in v or v.endswith('dst=/cov-target') for v in mounts))
        tail=argv[argv.index(IMAGE)+1:];self.assertEqual(tail[0],'-i')
        self.assertIn('FOCUS_EXECUTION_MANIFEST_SHA256='+'a'*64,tail)
        self.assertIn('KCU_NATIVE_SOURCE_SHA256='+'b'*64,tail)
        self.assertIn('LLVM_PROFILE_FILE=/artifacts/native-profiles/focus-%p-%m.profraw',tail)
        self.assertIn('--network',argv);self.assertEqual(argv[argv.index('--network')+1],'none')

    def test_native_cli_imports_new_contract_modules_without_runner_path_help(self):
        import builtins
        import importlib.machinery
        import runpy
        import sys
        original=builtins.__import__
        calls=[]
        def isolated_import(name,*args,**kwargs):
            if name in ('native_roles','native_contract'):
                found=importlib.machinery.PathFinder.find_spec(name,sys.path)
                self.assertIsNotNone(found,'native CLI requires its own coverage parent path')
                self.assertEqual(Path(found.origin).parent,Path(__file__).parent)
                calls.append(name)
            return original(name,*args,**kwargs)
        paths=[v for v in sys.path if 'scripts/coverage' not in v]
        with patch.object(sys,'path',paths),patch.object(builtins,'__import__',isolated_import):
            runpy.run_path(str(Path(__file__).parent/'native/run.py'),run_name='UNIT_import_only')
        self.assertEqual(set(calls),{'native_roles','native_contract'})

    def test_native_supervisor_reexec_preserves_isolation_and_no_bytecode_on_both_interpreters(self):
        from native import run as native_run
        from io_paths import IdentityIO
        import os
        import sys
        out=self.f.workspace/'tmp/coverage-required/native/123-1'
        source=self.f.plan['source_snapshot'];anchor=self.f.plan['anchor']
        argv=[str(out),'--workspace',str(self.f.workspace),'--source-snapshot',source['path'],'--source-snapshot-sha256',source['sha256'],
            '--reviewed-anchor',anchor['path'],'--reviewed-anchor-sha256',anchor['sha256'],'--canonical-cargo','/UNIT/cargo',
            '--image-id',IMAGE,'--image-receipt','/UNIT/image.json','--image-receipt-sha256','a'*64,'--cohort-id','123-1',
            '--code-origin','/UNIT/code.json','--code-origin-sha256','b'*64,'--execution-source','/UNIT/source.json','--execution-source-sha256','c'*64]
        captured=[]
        class Captured(Exception):pass
        def fake_exec(executable,arguments):captured.append((executable,arguments));raise Captured()
        with patch.dict(os.environ,{'PYTHONDONTWRITEBYTECODE':''}),patch.object(native_run.os,'execv',fake_exec),self.assertRaises(Captured):
            native_run.run_native(argv,native_run.parse_args(argv),io=IdentityIO())
        executable,args=captured[0];self.assertEqual(executable,sys.executable)
        self.assertEqual(args[:4],[sys.executable,'-I','-S','-B'])
        second=args.index('--')+1;self.assertEqual(args[second:second+4],[sys.executable,'-I','-S','-B'])
        self.assertEqual(args[second+5:second+6],['--lease-held'])
        self.assertEqual(args[second+6:],argv)

    def test_self_contained_image_preserves_existing_gui_fonts_and_software_rendering(self):
        docker=(Path(__file__).parent/'native/Dockerfile').read_text()
        required=('clang cmake pkg-config libclang-dev libfontconfig1-dev libfreetype6-dev '
            'libx11-dev libx11-xcb-dev libxcb1-dev libxcb-shape0-dev libxcb-xfixes0-dev '
            'libxcb-xkb-dev libxcb-render0-dev libxcb-randr0-dev libxcb-sync-dev '
            'libxkbcommon-dev libxkbcommon-x11-dev libxcb-imdkit-dev libwayland-dev '
            'libasound2-dev libgtk-3-dev libssl-dev libvulkan-dev xvfb xauth x11-utils '
            'xdotool imagemagick mesa-vulkan-drivers libgl1-mesa-dri fonts-dejavu-core fonts-noto-cjk '
            'x11-apps openbox ca-certificates openssl python3 curl xclip ibus ibus-mozc python3-pil dbus-x11')
        for package in required.split():self.assertIn(package,docker.split())
        self.assertIn('ENV LIBGL_ALWAYS_SOFTWARE=1',docker)
        self.assertIn('mesa-vulkan-drivers=25.0.7-2~bpo12+1',docker)
        self.assertNotIn('FROM kcu-',docker)
