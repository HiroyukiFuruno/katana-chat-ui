"""Job-local installed LLVM executors; artifact tools remain immutable input data."""
import os
from pathlib import Path
import subprocess
from common import require
from execution_authority import file_identity
from plan import COMPILER
from io_paths import canonical_path,safe_components


class ToolAuthority:
    def __init__(self,paths,versions,host):
        require(set(paths)==set(versions)=={'llvm_cov','llvm_profdata'},'actual LLVM executor set differs')
        require(isinstance(host,str) and host,'actual tool target absent')
        self.paths={name:safe_components(canonical_path(path)) for name,path in paths.items()}
        self.records={name:{'path':str(path),**file_identity(path),'version':versions[name],'host':host} for name,path in self.paths.items()}
        require(all(row['mode']=='100755' and '23.1.5-rust-1.100.1-stable' in row['version'] for row in self.records.values()),'actual LLVM executor version/mode differs')

    def verify(self):
        for name,path in self.paths.items():
            require(file_identity(path)=={key:self.records[name][key] for key in ('sha256','mode')},'installed LLVM executor changed')

    def executable(self,name):
        self.verify();require(name in self.paths,'unknown LLVM executor');return self.paths[name]


def installed_tools():
    forbidden=('LLVM_COV','LLVM_PROFDATA','RUSTC','RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER')
    require(not any(os.environ.get(name) for name in forbidden),'unreviewed tool executor override')
    def call(argv):
        result=subprocess.run(argv,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,check=False)
        require(type(result.returncode) is int and result.returncode==0 and not result.stderr,'installed tool identity command failed')
        return result.stdout
    compiler=call(['rustc','-vV'])
    for label,key in [('release','release'),('commit-hash','commit'),('LLVM version','llvm')]:require(label+': '+COMPILER[key] in compiler,'aggregate compiler/LLVM family differs')
    hosts=[line[6:] for line in compiler.splitlines() if line.startswith('host: ')];require(len(hosts)==1,'aggregate tool target missing')
    sysroot=Path(call(['rustc','--print','sysroot']).strip())
    paths={name:sysroot/'lib/rustlib'/hosts[0]/'bin'/binary for name,binary in [('llvm_cov','llvm-cov'),('llvm_profdata','llvm-profdata')]}
    versions={name:call([str(path),'--version']) for name,path in paths.items()}
    authority=ToolAuthority(paths,versions,hosts[0])
    authority.compiler_observation={'argv':['rustc','-vV'],'stdout':compiler,'sysroot':str(sysroot),'compiler':dict(COMPILER)}
    return authority
