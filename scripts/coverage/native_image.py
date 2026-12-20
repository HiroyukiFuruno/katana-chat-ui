"""Build the declared CI native image once, then use only its resolved ID."""
import json
from pathlib import Path
import re
import subprocess
from artifacts import require
from common import sha256
from directory_io import existing_directory
from native_contract import image_id

BASE='rust:1.100.1-bookworm'


def build_image(workspace,staging,source_snapshot):
    workspace=Path(workspace)
    with existing_directory(staging) as parent,parent.child('ci-image') as directory:
        commands=[]
        def invoke(argv,label):
            with directory.create_file(label+'.stdout') as stdout,directory.create_file(label+'.stderr') as stderr:
                result=subprocess.run(argv,cwd=workspace,stdout=stdout,stderr=stderr,check=False)
            value={'argv':list(map(str,argv)),'cwd':str(workspace),'exit':result.returncode,
                'stdout_text':(directory.path/(label+'.stdout')).read_text(),
                'stderr_text':(directory.path/(label+'.stderr')).read_text()}
            commands.append(value)
            require(type(result.returncode) is int and result.returncode==0,'native CI image command failed')
            return value
        invoke(['docker','pull','--platform','linux/arm64',BASE],'base-pull')
        inspected=invoke(['docker','image','inspect',BASE],'base-inspect')
        require(not inspected['stderr_text'],'base inspect diagnostic')
        rows=json.loads(inspected['stdout_text']);require(len(rows)==1,'base image identity ambiguous')
        base=rows[0];image_id(base['Id'])
        require(base['Os']=='linux' and base['Architecture']=='arm64' and BASE in base['RepoTags'],'primary base architecture/tag differs')
        digests=[v for v in base['RepoDigests'] if re.fullmatch(r'(?:docker.io/library/)?rust@sha256:[0-9a-f]{64}',v)]
        require(len(digests)==1,'primary Rust base RepoDigest absent/ambiguous');digest=digests[0]
        iid=directory.path/'native.iid'
        argv=['docker','build','--platform','linux/arm64','--cpu-period','100000','--cpu-quota','200000',
            '--file','scripts/coverage/native/Dockerfile','--build-arg','NATIVE_BASE_IMAGE='+digest,
            '--iidfile',str(iid),'scripts/coverage/native']
        built=invoke(argv,'native-build');identity=image_id(iid.read_text().strip())
        inspected=invoke(['docker','image','inspect',identity],'native-inspect')
        rows=json.loads(inspected['stdout_text'])
        require(not inspected['stderr_text'] and len(rows)==1 and rows[0]['Id']==identity
            and rows[0]['Os']=='linux' and rows[0]['Architecture']=='arm64','built native image identity differs')
        receipt={'schema':'native-ci-image-v1','versioned_base':BASE,'base_repo_digest':digest,
            'base_image_id':base['Id'],'image_id':identity,'inspect_id':rows[0]['Id'],'build_exit':built['exit'],
            'dockerfile_sha256':sha256(workspace/'scripts/coverage/native/Dockerfile'),
            'source_snapshot':source_snapshot,'commands':commands,'iidfile_text':iid.read_text()}
        directory.write_json('image-build-receipt.json',receipt)
        return identity,directory.path/'image-build-receipt.json'
