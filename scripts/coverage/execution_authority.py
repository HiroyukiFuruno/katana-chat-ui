"""Explicit trusted executing code and read-only candidate Git authorities."""
import hashlib
import ast
import inspect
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

GIT=Path('/usr/bin/git')


def file_identity(path):
    path=safe_components(canonical_path(path));value=path.stat()
    require(stat.S_ISREG(value.st_mode),'authority file is not regular')
    return {'sha256':sha256(path),'mode':'100755' if value.st_mode&0o100 else '100644'}


def git_files(directory):
    result={}
    for path in sorted(directory.rglob('*')):
        safe_components(path)
        if path.is_dir():continue
        require(path.is_file(),'unsupported Git authority entry')
        result[str(path.relative_to(directory))]=file_identity(path)
    require('HEAD' in result and (directory/'objects').is_dir(),'Git objectstore authority missing')
    require(not {'objects/info/alternates','objects/info/http-alternates'}&set(result),'external Git objectstore authority unsupported')
    return result


class GitAuthority:
    def __init__(self,checkout,candidate_head):
        self.checkout=safe_components(canonical_path(checkout));self.gitdir=safe_components(self.checkout/'.git')
        require(self.checkout.is_dir() and self.gitdir.is_dir(),'explicit candidate Git directory required')
        require(isinstance(candidate_head,str) and re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}',candidate_head),'exact Git candidate HEAD required')
        self.candidate_head=candidate_head;self.tool=file_identity(GIT)
        require(self.tool['mode']=='100755','fixed Git executable is not executable')
        self.identity=git_files(self.gitdir)
        self.inode=(self.gitdir.stat().st_dev,self.gitdir.stat().st_ino)

    def verify(self):
        safe_components(self.gitdir)
        require(self.gitdir.is_dir() and (self.gitdir.stat().st_dev,self.gitdir.stat().st_ino)==self.inode
                and git_files(self.gitdir)==self.identity and file_identity(GIT)==self.tool,'Git authority replaced or changed')

    def invoke(self,args,*,input=None):
        allowed={('rev-parse','HEAD'),('rev-parse',self.candidate_head+'^{tree}'),('ls-tree','-rz','--full-tree',self.candidate_head),
            ('cat-file','--batch'),('status','--porcelain','--untracked-files=all'),('ls-files','--cached','--others','--exclude-standard','-z')}
        require(tuple(args) in allowed,'non-readonly or unreviewed Git argv')
        self.verify()
        argv=[str(GIT),'--no-optional-locks','--literal-pathspecs','--git-dir='+str(self.gitdir),
              '--work-tree='+str(self.checkout),'-c','core.fsmonitor=false','-c','core.hooksPath=/dev/null',
              '-c','core.untrackedCache=false',*args]
        env={key:value for key,value in os.environ.items() if not key.startswith('GIT_')}
        env.update(PATH='/usr/bin:/bin',GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_SYSTEM='/dev/null',
            GIT_CONFIG_GLOBAL='/dev/null',GIT_OPTIONAL_LOCKS='0',GIT_NO_REPLACE_OBJECTS='1',GIT_NO_LAZY_FETCH='1')
        result=subprocess.run(argv,input=input,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                              cwd=self.checkout,env=env,check=False)
        require(result.returncode==0 and not result.stderr,'readonly Git authority command failed')
        self.verify();return result.stdout

    def objects(self,oids,kind):
        require(all(isinstance(oid,str) and re.fullmatch('[0-9a-f]{'+str(len(self.candidate_head))+'}',oid) for oid in oids),'Git object input is not an exact OID')
        raw=self.invoke(['cat-file','--batch'],input=''.join(oid+'\n' for oid in oids).encode())
        result={};offset=0
        for oid in oids:
            end=raw.find(b'\n',offset);require(end>=offset,'Git object header truncated')
            header=raw[offset:end].decode().split()
            require(len(header)==3 and header[:2]==[oid,kind],'Git authority returned wrong object/kind')
            size=int(header[2]);require(size>=0,'Git object size negative')
            start=end+1;finish=start+size
            require(finish<len(raw) and raw[finish:finish+1]==b'\n','Git object payload truncated')
            body=raw[start:finish];prefix=kind.encode()+b' '+str(len(body)).encode()+b'\0'
            digest=(hashlib.sha1 if len(oid)==40 else hashlib.sha256)(prefix+body).hexdigest()
            require(digest==oid,'Git object bytes do not match object ID')
            result[oid]=body;offset=finish+1
        require(offset==len(raw),'extra Git object output');return result

    def tree(self,head):
        commit=self.objects([head],'commit')[head];first=commit.split(b'\n',1)[0]
        require(first.startswith(b'tree '),'candidate commit tree absent')
        tree_id=first[5:].decode();require(re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}',tree_id) and len(tree_id)==len(head),'candidate tree OID differs')
        pending=[('',tree_id)];result={};seen=set()
        while pending:
            prefix,oid=pending.pop();require((prefix,oid) not in seen,'cyclic candidate tree');seen.add((prefix,oid))
            raw=self.objects([oid],'tree')[oid];offset=0;names=set();width=len(oid)//2
            while offset<len(raw):
                space=raw.find(b' ',offset);nul=raw.find(b'\0',space+1)
                require(space>=offset and nul>space and nul+1+width<=len(raw),'Git tree entry truncated')
                mode=raw[offset:space].decode();name=raw[space+1:nul].decode();child=raw[nul+1:nul+1+width].hex()
                require(name not in ('','.','..') and '/' not in name and '\\' not in name and name not in names,'Git tree path alias')
                names.add(name);path=prefix+name;offset=nul+1+width
                if mode=='40000':pending.append((path+'/',child));continue
                require(mode in {'100644','100755'},'unsupported candidate Git mode')
                if not path.startswith(('tmp/','.codex-attachments/')):result[path]={'mode':mode,'oid':child}
        return tree_id,result

    def bind(self,snapshot,modes):
        from commit_binding import parse_tree,verify_tree_snapshot,verify_blob_stream
        head=self.invoke(['rev-parse','HEAD']).decode().strip()
        require(head==self.candidate_head,'Git authority is a different candidate HEAD')
        require(not self.invoke(['status','--porcelain','--untracked-files=all']),'candidate authority worktree is dirty')
        names=self.invoke(['ls-files','--cached','--others','--exclude-standard','-z']).decode().split('\0')
        names={name for name in names if name and not name.startswith(('tmp/','.codex-attachments/'))}
        require(names==set(snapshot),'candidate authority source path closure differs')
        for name in names:
            require(not Path(name).is_absolute() and '..' not in Path(name).parts,'candidate authority path escape')
            require(file_identity(self.checkout/name)=={'sha256':snapshot[name],'mode':modes[name]},'candidate authority source bytes/mode differ')
        tree_id,tree=self.tree(head)
        require(tree==parse_tree(self.invoke(['ls-tree','-rz','--full-tree',head])),'Git tree traversal/ls-tree identity differs')
        verify_tree_snapshot(tree,snapshot,modes)
        requested=[(name,tree[name]['oid']) for name in sorted(snapshot)]
        blobs=self.objects([oid for name,oid in requested],'blob')
        require(all(hashlib.sha256(blobs[oid]).hexdigest()==snapshot[name] for name,oid in requested),'committed blob differs from measured snapshot')
        require(self.invoke(['rev-parse',head+'^{tree}']).decode().strip()==tree_id,'Git commit/tree authority differs')
        require(re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}',tree_id),'Git authority tree ID absent')
        self.verify()
        return {'candidate_head':head,'tree':tree_id,'paths':len(snapshot),'all_candidate_blobs_sha256_match':True,
            'all_modes_match':True,'git_directory':str(self.gitdir),'git_binary':dict(self.tool),
            'git_store_sha256':hashlib.sha256(json.dumps(self.identity,sort_keys=True).encode()).hexdigest()}


def code_objects(code):
    result={code.co_qualname:code}
    for child in code.co_consts:
        if isinstance(child,types.CodeType):result.update(code_objects(child))
    return result


def functions(value):
    # class内のsource定義はdeclared_bindingsが全件検査する。dataclass生成関数はsource定義ではない。
    if inspect.isfunction(value):yield value


def declared_bindings(module,nodes,verify,prefix=''):
    for node in nodes:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
            value=vars(module).get(node.name)
            if isinstance(value,(classmethod,staticmethod)):value=value.__func__
            if isinstance(value,property):value=value.fget
            require(inspect.isfunction(value),'executing declared function binding missing: '+prefix+node.name)
            verify(value,prefix+node.name)
        elif isinstance(node,ast.ClassDef):
            value=vars(module).get(node.name);require(inspect.isclass(value),'executing declared class binding missing')
            declared_bindings(value,node.body,verify,prefix+node.name+'.')
        elif isinstance(node,ast.ImportFrom) and node.module in sys.modules:
            imported=sys.modules[node.module];filename=getattr(imported,'__file__','')
            if '/scripts/coverage/' in str(filename):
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
        self.expected={name for name in snapshot if name.startswith('scripts/coverage/') and name.endswith('.py')}
        require(self.expected,'pinned collector module source missing')
        self.runtime_path=str(safe_components(Path(contextlib.__file__).resolve()))
        self.runtime_identity=file_identity(self.runtime_path)
        self.records=self.verify()

    def verify(self):
        source_root=self.root/'scripts/coverage';actual=set()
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
            if '/scripts/coverage/' in str(path):
                require(path.is_absolute() and path.is_relative_to(source_root),'executing coverage module came from a different physical authority')
            if not path.is_absolute() or not path.is_relative_to(source_root):continue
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
