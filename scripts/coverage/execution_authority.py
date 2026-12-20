"""Explicit trusted executing code and read-only candidate Git authorities."""
import hashlib
import ast
import inspect
import importlib.util
import contextlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import types
from common import require,sha256
from io_paths import canonical_path,safe_components
from git_authority import file_identity, git_files, GitAuthority

GIT=Path('/usr/bin/git')
SCRIPT_ROOTS=('scripts/coverage', 'scripts/verification')








def code_objects(code):
    result={code.co_qualname:code}
    for child in code.co_consts:
        if isinstance(child,types.CodeType):result.update(code_objects(child))
    return result


def functions(value):
    # class内のsource定義はdeclared_bindingsが全件検査する。dataclass生成関数はsource定義ではない。
    if inspect.isfunction(value):yield value


def declared_bindings(module,nodes,verify,prefix='',package=None):
    package=package if package is not None else getattr(module,'__package__',None)
    for node in nodes:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
            value=vars(module).get(node.name)
            if isinstance(value,(classmethod,staticmethod)):value=value.__func__
            if isinstance(value,property):value=value.fget
            require(inspect.isfunction(value),'executing declared function binding missing: '+prefix+node.name)
            verify(value,prefix+node.name)
        elif isinstance(node,ast.ClassDef):
            value=vars(module).get(node.name);require(inspect.isclass(value),'executing declared class binding missing')
            declared_bindings(value,node.body,verify,prefix+node.name+'.',package)
        elif isinstance(node,ast.ImportFrom):
            name=importlib.util.resolve_name('.'*node.level+(node.module or ''),package) if node.level else node.module
            if name not in sys.modules:continue
            imported=sys.modules[name];filename=getattr(imported,'__file__','')
            if any('/'+root+'/' in str(filename) for root in SCRIPT_ROOTS):
                for item in node.names:
                    if item.name!='*':require(getattr(module,item.asname or item.name,None) is getattr(imported,item.name,None),
                        'executing coverage import binding changed: '+item.name)


def cell_values(function):
    require(len(function.__closure__ or ())==len(function.__code__.co_freevars),'wrapper closure shape differs')
    try:return {name:cell.cell_contents for name,cell in zip(function.__code__.co_freevars,function.__closure__ or ())}
    except ValueError:require(False,'wrapper has an empty closure cell')


def callable_chain(function,declared,path,compiled,owners,runtime_path,io_path,class_owners):
    seen=set();chain=[]
    while True:
        require(inspect.isfunction(function) and id(function) not in seen,'invalid/cyclic executing wrapper chain')
        seen.add(id(function));code=function.__code__;filename=code.co_filename
        require(filename in compiled and code.co_qualname in compiled[filename]
                and code==compiled[filename][code.co_qualname],'executing wrapper code/source differs from pinned bytes: '+filename+':'+code.co_qualname)
        require(any(function.__globals__ is owner for owner in owners.get(filename,[])),
                'executing wrapper globals differ from source module')
        cells=cell_values(function);inner=getattr(function,'__wrapped__',None)
        chain.append((filename,code.co_qualname))
        if inner is None:
            require(filename==path and (declared is None or code.co_qualname==declared),'executing inner declaration differs')
            if cells:
                owner=class_owners.get((filename,code.co_qualname.rsplit('.',1)[0]))
                ordinary=set(cells)=={'__class__'} and cells['__class__'] is owner and owner is not None
                namespace=cells.get('__classdict__')
                annotation=(code.co_name=='__annotate__' and set(cells)=={'__classdict__'}
                    and owner is not None and type(namespace) is dict
                    and namespace.keys()==vars(owner).keys()
                    and all(value is vars(owner)[key] for key,value in namespace.items()))
                require(ordinary or annotation,'unreviewed raw function closure: '+code.co_qualname+' '+str(sorted(cells)))
            return chain
        # io_pathsはmatrix下にある。qualnameと実source pathの両方を固定する。
        allowed=None
        if filename==io_path and code.co_qualname in {'io_operation.<locals>.wrapped','io_method.<locals>.wrapped'}:
            allowed='function'
        elif filename==runtime_path and code.co_qualname=='contextmanager.<locals>.helper':allowed='func'
        require(allowed is not None and set(cells)=={allowed} and cells[allowed] is inner,
                'wrapper closure delegation differs from __wrapped__')
        function=inner


class CodeAuthority:
    def __init__(self,trusted_root,snapshot,modes):
        self.root=safe_components(canonical_path(trusted_root));self.snapshot=dict(snapshot);self.modes=dict(modes)
        self.expected={name for name in snapshot if any(name.startswith(root+'/') for root in SCRIPT_ROOTS) and name.endswith('.py')}
        require(self.expected,'pinned collector module source missing')
        self.runtime_path=str(safe_components(Path(contextlib.__file__).resolve()))
        self.runtime_identity=file_identity(self.runtime_path)
        self.records=self.verify()

    def verify(self):
        source_roots=tuple(self.root/root for root in SCRIPT_ROOTS);actual=set()
        for source_root in source_roots:
            for path in source_root.rglob('*'):
                safe_components(path)
                if path.is_file() and path.suffix in {'.py','.pyc'}:actual.add(str(path.relative_to(self.root)))
        require(actual==self.expected,'trusted collector module closure/cache differs from pinned source')
        records={}
        for name in sorted(self.expected):
            identity=file_identity(self.root/name)
            require(identity=={'sha256':self.snapshot[name],'mode':self.modes[name]},'trusted executing module bytes/mode differ: '+name)
            records[name]=identity
        require(file_identity(self.runtime_path)==self.runtime_identity,'trusted runtime wrapper source changed')
        compiled={}
        for relative in records:
            path=str(self.root/relative)
            compiled[path]=code_objects(compile(Path(path).read_bytes(),path,'exec',dont_inherit=True,optimize=sys.flags.optimize))
        compiled[self.runtime_path]=code_objects(compile(Path(self.runtime_path).read_bytes(),self.runtime_path,'exec',dont_inherit=True,optimize=sys.flags.optimize))
        owners={self.runtime_path:[contextlib.__dict__]}
        for module in tuple(sys.modules.values()):
            filename=getattr(module,'__file__',None)
            if filename in compiled:owners.setdefault(filename,[]).append(vars(module))
        loaded=[];chains={};class_owners={}
        def classes(namespace):
            for value in tuple(namespace.values()):
                if inspect.isclass(value) and value.__module__ in sys.modules and id(value) not in class_seen:
                    class_seen.add(id(value));class_owners[(getattr(sys.modules[value.__module__],'__file__',None),value.__qualname__)]=value;classes(vars(value))
        class_seen=set()
        for module in tuple(sys.modules.values()):
            if getattr(module,'__file__',None) in compiled:classes(vars(module))
        for name,module in tuple(sys.modules.items()):
            filename=getattr(module,'__file__',None)
            if not filename:continue
            path=Path(filename)
            if any('/'+root+'/' in str(path) for root in SCRIPT_ROOTS):
                require(path.is_absolute() and any(path.is_relative_to(root) for root in source_roots),'executing coverage module came from a different physical authority')
            if not path.is_absolute() or not any(path.is_relative_to(root) for root in source_roots):continue
            relative=str(path.relative_to(self.root));require(relative in records,'unreviewed loaded coverage module')
            raw=path.read_bytes()
            def verify(function,declared=None):
                chain=callable_chain(function,declared,str(path),compiled,owners,self.runtime_path,str(self.root/'scripts/coverage/matrix/io_paths.py'),class_owners)
                chains[name+':'+str(declared or function.__qualname__)]=chain
            declared_bindings(module,ast.parse(raw).body,verify)
            for value in vars(module).values():
                for function in functions(value):
                    if function.__module__!=name:continue
                    if function.__code__.co_filename=='<string>':continue
                    verify(function)
            loaded.append(name)
        require(loaded,'no trusted executing coverage modules identified')
        return {'files':records,'loaded_modules':sorted(loaded),'wrapper_chains':chains,'runtime_wrappers':{self.runtime_path:dict(self.runtime_identity)}}
