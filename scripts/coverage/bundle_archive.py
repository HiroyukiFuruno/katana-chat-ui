"""Bounded archive structure and member validation before staging."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import PurePosixPath
import stat
import unicodedata
import zipfile
from common import require

@dataclass(frozen=True)
class Limits:
    archive: int = 8 * 1024 ** 3
    expanded: int = 32 * 1024 ** 3
    file: int = 8 * 1024 ** 3
    manifest: int = 4 * 1024 ** 2
    members: int = 20000
    ratio: int = 1000


def unique_json(data):
    def pairs(items):
        result={}
        for key,value in items:
            require(key not in result,'duplicate bundle JSON key')
            result[key]=value
        return result
    return json.loads(data.decode('utf-8'),object_pairs_hook=pairs,
                      parse_constant=lambda value:require(False,'nonfinite bundle JSON'))


def sha_stream(stream):
    stream.seek(0)
    digest=hashlib.sha256()
    while block:=stream.read(1024*1024):digest.update(block)
    stream.seek(0)
    return digest.hexdigest()


def member_name(value):
    require(isinstance(value,str) and value and '\x00' not in value and '\\' not in value,
            'unsafe ZIP member name')
    require(unicodedata.normalize('NFC',value)==value,'ZIP Unicode alias')
    raw=value[:-1] if value.endswith('/') else value
    require(not raw.startswith('/') and all(part not in ('','.', '..') and ':' not in part
            and not part.endswith(('.', ' ')) for part in raw.split('/')),'ZIP traversal/drive/alias')
    require(str(PurePosixPath(raw))==raw,'noncanonical ZIP member')
    return raw


def preflight(archive, limits):
    infos=archive.infolist()
    require(0 < len(infos) <= limits.members,'ZIP member count limit')
    names,folded,total={},set(),0
    for info in infos:
        require(info.orig_filename==info.filename,'ZIP NUL/name truncation')
        name=member_name(info.filename)
        require(name not in names and name.casefold() not in folded,'duplicate/case-alias ZIP member')
        mode=info.external_attr>>16
        kind=stat.S_IFMT(mode)
        require(not mode & (stat.S_ISUID|stat.S_ISGID|stat.S_ISVTX),'special ZIP permission')
        require(kind in (0,stat.S_IFREG,stat.S_IFDIR),'symlink/special ZIP member')
        require(not info.flag_bits & 1 and info.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED),
                'encrypted/unsupported ZIP member')
        require(info.file_size >= 0 and info.compress_size >= 0 and info.file_size <= limits.file,
                'ZIP member size limit')
        require(info.file_size <= max(1,info.compress_size)*limits.ratio,'ZIP compression ratio limit')
        require(kind in ((0,stat.S_IFDIR) if info.is_dir() else (0,stat.S_IFREG)),'ZIP file type mismatch')
        if info.is_dir():require(name=='payload' and info.file_size==0,'unexpected ZIP directory')
        total+=info.file_size
        require(total <= limits.expanded,'ZIP expanded size limit')
        names[name]=info;folded.add(name.casefold())
    for name,info in names.items():
        require(not any(parent in names and not names[parent].is_dir()
                for parent in map(str,PurePosixPath(name).parents) if parent!='.'),'ZIP file/directory collision')
    return names
