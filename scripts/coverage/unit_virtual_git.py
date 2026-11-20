"""UNIT-only virtual Git T metadata; never writes the candidate or executes Git."""
from contextlib import contextmanager,ExitStack
from pathlib import Path
from unittest.mock import patch
from unit_v7_fixture import CODE_ROOT


@contextmanager
def virtual_code_git(engine):
    virtual=CODE_ROOT/'.git';physical=engine.f.workspace/'.git'
    originals={name:getattr(Path,name) for name in ('stat','read_bytes','rglob','is_dir','is_file','open')}
    def mapped(path):return physical/path.relative_to(virtual) if path==virtual or path.is_relative_to(virtual) else path
    def stat(path,*args,**kwargs):return originals['stat'](mapped(path),*args,**kwargs)
    def read(path):return originals['read_bytes'](mapped(path))
    def open_file(path,mode='r',*args,**kwargs):
        if mapped(path)!=path and any(letter in mode for letter in 'wax+'):raise AssertionError('UNIT virtual Git is readonly')
        return originals['open'](mapped(path),mode,*args,**kwargs)
    def directory(path,*args,**kwargs):return originals['is_dir'](mapped(path),*args,**kwargs)
    def file(path,*args,**kwargs):return originals['is_file'](mapped(path),*args,**kwargs)
    def glob(path,*args,**kwargs):
        if path==virtual:return iter(virtual/item.relative_to(physical) for item in originals['rglob'](physical,*args,**kwargs))
        return originals['rglob'](path,*args,**kwargs)
    def command(argv,**kwargs):
        if argv[0]=='/usr/bin/git' and '--work-tree='+str(CODE_ROOT) in argv:
            translated=[v.replace('--git-dir='+str(virtual),'--git-dir='+str(physical)).replace('--work-tree='+str(CODE_ROOT),'--work-tree='+str(engine.f.workspace)) for v in argv]
            return engine.git.run(translated,**dict(kwargs,cwd=engine.f.workspace))
        return engine.subprocess(argv,**kwargs)
    with ExitStack() as stack:
        for name,function in [('stat',stat),('read_bytes',read),('rglob',glob),('is_dir',directory),('is_file',file),('open',open_file)]:stack.enter_context(patch.object(Path,name,function))
        stack.enter_context(patch('subprocess.run',side_effect=command));yield
