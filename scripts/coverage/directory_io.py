"""POSIX directory capabilities: pin every ancestor before relative creation/write."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
from common import require,InvalidEvidence
from io_paths import canonical_path

DIRECTORY_FLAGS=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
FILE_FLAGS=os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC


def _basename(name):
    require(isinstance(name,str) and name not in ('','.','..') and '/' not in name
            and '\\' not in name and '\x00' not in name,'unsafe directory capability name')
    return name


def _existing_chain(path):
    path=canonical_path(path)
    require(path.anchor=="/","directory capability requires a canonical POSIX root")
    opened=[]
    try:
        opened.append(os.open('/',DIRECTORY_FLAGS))
        for part in path.parts[1:]:
            opened.append(os.open(_basename(part),DIRECTORY_FLAGS,dir_fd=opened[-1]))
        return opened
    except BaseException:
        for fd in reversed(opened):os.close(fd)
        raise


def _identity(fd):
    value=os.fstat(fd)
    return value.st_dev,value.st_ino


class Directory:
    def __init__(self,path,fd):self.path,self.fd=path,fd

    def verify(self):
        current=_existing_chain(self.path)
        try:require(_identity(current[-1])==_identity(self.fd),'directory capability path replaced')
        finally:
            for fd in reversed(current):os.close(fd)

    @contextmanager
    def child(self,name,*,fresh=True):
        name=_basename(name)
        if fresh:os.mkdir(name,0o700,dir_fd=self.fd)
        else:
            try:os.mkdir(name,0o700,dir_fd=self.fd)
            except FileExistsError:pass
        fd=os.open(name,DIRECTORY_FLAGS,dir_fd=self.fd)
        child=Directory(self.path/name,fd)
        try:
            yield child
            child.verify()
        finally:os.close(fd)

    @contextmanager
    def create_file(self,name,*,mode=0o600):
        fd=os.open(_basename(name),FILE_FLAGS,mode,dir_fd=self.fd)
        with os.fdopen(fd,'wb') as stream:yield stream

    def write_json(self,name,value):
        raw=(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
        with self.create_file(name) as output:output.write(raw)


@contextmanager
def existing_directory(path):
    opened=_existing_chain(path)
    directory=Directory(canonical_path(path),opened[-1])
    try:
        yield directory
        directory.verify()
    finally:
        for fd in reversed(opened):os.close(fd)


@contextmanager
def fresh_directory(trusted_root,destination):
    root,target=canonical_path(trusted_root),canonical_path(destination)
    require(target!=root and target.is_relative_to(root),'fresh directory outside trusted root')
    relative=target.relative_to(root).parts
    opened=_existing_chain(root)
    try:
        for index,part in enumerate(relative):
            if index==len(relative)-1:
                os.mkdir(_basename(part),0o700,dir_fd=opened[-1])
            else:
                try:os.mkdir(_basename(part),0o700,dir_fd=opened[-1])
                except FileExistsError:pass
            opened.append(os.open(_basename(part),DIRECTORY_FLAGS,dir_fd=opened[-1]))
        result=Directory(target,opened[-1])
        yield result
        result.verify()
    finally:
        for fd in reversed(opened):os.close(fd)
