"""Virtual filesystem race injection only; no OS rename/symlink race is executed."""
import errno
import io
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import directory_io
from common import InvalidEvidence


class Node:
    next_inode=10
    def __init__(self,kind='dir',target=None):
        Node.next_inode+=1;self.ino=Node.next_inode;self.kind=kind
        self.entries={};self.target=target;self.data=b''


class VirtualFS:
    def __init__(self):
        self.root=Node();self.trusted=Node();self.allowed=Node();self.outside=Node()
        self.root.entries={'trusted':self.trusted,'outside':self.outside}
        self.trusted.entries={'allowed':self.allowed}
        self.fds={};self.sequence=100;self.events=[];self.before_open=None;self.before_mkdir=None
    def descriptor(self,node):
        self.sequence+=1;self.fds[self.sequence]=node;return self.sequence
    def open(self,name,flags,mode=0o777,*,dir_fd=None):
        self.events.append(('open',name,flags,dir_fd))
        if self.before_open:self.before_open(name,dir_fd)
        if name=='/':
            assert dir_fd is None and flags&os.O_DIRECTORY and flags&os.O_NOFOLLOW
            return self.descriptor(self.root)
        assert dir_fd in self.fds and '/' not in name and flags&os.O_NOFOLLOW
        parent=self.fds[dir_fd]
        if flags&os.O_CREAT:
            if name in parent.entries:raise FileExistsError(name)
            node=Node('file');parent.entries[name]=node
            self.events.append(('create',parent.ino,name));return self.descriptor(node)
        if name not in parent.entries:raise FileNotFoundError(name)
        node=parent.entries[name]
        if node.kind=='link':raise OSError(errno.ELOOP,'virtual symlink')
        if flags&os.O_DIRECTORY and node.kind!='dir':raise NotADirectoryError(name)
        return self.descriptor(node)
    def mkdir(self,name,mode=0o777,*,dir_fd=None):
        if self.before_mkdir:self.before_mkdir(name,dir_fd)
        assert dir_fd in self.fds and '/' not in name
        parent=self.fds[dir_fd]
        if name in parent.entries:raise FileExistsError(name)
        parent.entries[name]=Node();self.events.append(('mkdir',parent.ino,name))
    def close(self,fd):del self.fds[fd]
    def fstat(self,fd):return SimpleNamespace(st_dev=1,st_ino=self.fds[fd].ino)
    def fdopen(self,fd,mode):
        owner=self
        class Stream(io.BytesIO):
            def close(self):
                if not self.closed:
                    node=owner.fds[fd];node.data=self.getvalue()
                    owner.events.append(('write',node.ino,len(node.data)));owner.close(fd)
                super().close()
        return Stream()
    def replace_ancestor(self):
        self.root.entries['old_trusted']=self.trusted
        self.root.entries['trusted']=Node('link',self.outside)
    def replace_allowed(self):
        self.trusted.entries['old_allowed']=self.allowed
        self.trusted.entries['allowed']=Node('link',self.outside)
    def legacy_absolute_mkdir(self,path):
        node=self.root
        parts=Path(path).parts[1:]
        for part in parts[:-1]:
            node=node.entries[part]
            if node.kind=='link':node=node.target
        node.entries[parts[-1]]=Node();self.events.append(('legacy-write',node.ino,parts[-1]))


class DirectoryCapabilityTests(unittest.TestCase):
    def test_virtual_positive_control_old_absolute_creation_writes_outside(self):
        fs=VirtualFS();fs.replace_allowed()
        fs.legacy_absolute_mkdir('/trusted/allowed/new')
        self.assertIn('new',fs.outside.entries)

    def test_ancestor_replaced_before_root_acquisition_fails_before_creation(self):
        fs=VirtualFS()
        def attack(name,fd):
            if name=='trusted':fs.before_open=None;fs.replace_ancestor()
        fs.before_open=attack
        with patch.object(directory_io,'os',fs),self.assertRaises(OSError):
            with directory_io.fresh_directory(Path('/trusted'),Path('/trusted/allowed/new')):self.fail('must not yield')
        self.assertEqual(fs.outside.entries,{})
        self.assertFalse(any(event[0] in {'create','mkdir','write'} for event in fs.events))
        self.assertEqual(fs.fds,{})

    def test_parent_replaced_before_relative_open_cannot_create_external_leaf(self):
        fs=VirtualFS()
        def attack(name,fd):
            if name=='allowed':fs.before_open=None;fs.replace_allowed()
        fs.before_open=attack
        with patch.object(directory_io,'os',fs),self.assertRaises(OSError):
            with directory_io.fresh_directory(Path('/trusted'),Path('/trusted/allowed/new')):self.fail('must not yield')
        self.assertEqual(fs.outside.entries,{})
        self.assertFalse(any(event[0] in {'create','mkdir','write'} for event in fs.events))
        self.assertEqual(fs.fds,{})

    def test_alias_after_parent_fd_acquisition_stays_in_original_inode_and_does_not_publish(self):
        fs=VirtualFS();published=False
        def attack(name,fd):
            if name=='new':fs.before_mkdir=None;fs.replace_allowed()
        fs.before_mkdir=attack
        with patch.object(directory_io,'os',fs),self.assertRaises(OSError):
            with directory_io.fresh_directory(Path('/trusted'),Path('/trusted/allowed/new')) as directory:
                directory.write_json('evidence.json',{'UNIT':True})
            published=True
        self.assertFalse(published);self.assertEqual(fs.outside.entries,{})
        self.assertIn('new',fs.allowed.entries)
        self.assertEqual(fs.fds,{})

    def test_normal_parent_and_payload_file_use_only_nofollow_dirfd_operations(self):
        fs=VirtualFS()
        with patch.object(directory_io,'os',fs):
            with directory_io.fresh_directory(Path('/trusted'),Path('/trusted/parents/new')) as directory:
                with directory.child('payload') as payload:
                    payload.write_json('record.json',{'UNIT':True})
                    with self.assertRaises(FileExistsError):payload.write_json('record.json',{'UNIT':'overwrite'})
                    with self.assertRaises(InvalidEvidence):payload.write_json('../outside',{'UNIT':True})
        self.assertEqual(fs.outside.entries,{})
        self.assertEqual(fs.fds,{})
        self.assertTrue(all(event[1]=='/' or event[3] is not None for event in fs.events if event[0]=='open'))

    def test_new_intermediate_replaced_before_open_is_rejected(self):
        fs=VirtualFS()
        def attack(name,fd):
            if name=='parents':
                fs.before_open=None;parent=fs.fds[fd]
                parent.entries['old_parents']=parent.entries['parents'];parent.entries['parents']=Node('link',fs.outside)
        fs.before_open=attack
        with patch.object(directory_io,'os',fs),self.assertRaises(OSError):
            with directory_io.fresh_directory(Path('/trusted'),Path('/trusted/parents/new')):self.fail('must not yield')
        self.assertEqual(fs.outside.entries,{})
        self.assertEqual(fs.fds,{})

    def test_all_new_output_creation_routes_share_the_capability_primitive(self):
        import ast
        root=Path(__file__).parent
        for name in ('safe_bundle.py','transport_fetch.py','package_bundle.py','transport_restore.py'):
            source=(root/name).read_text();tree=ast.parse(source)
            absolute_writes=[]
            for call in ast.walk(tree):
                if not isinstance(call,ast.Call):continue
                if isinstance(call.func,ast.Attribute) and call.func.attr in {'mkdir','write_text','write_bytes'}:
                    absolute_writes.append(ast.get_source_segment(source,call))
                if isinstance(call.func,ast.Attribute) and call.func.attr=='open':
                    modes=[arg.value for arg in call.args if isinstance(arg,ast.Constant) and isinstance(arg.value,str)]
                    if any(mode in {'wb','xb','w','x','ab'} for mode in modes):
                        absolute_writes.append(ast.get_source_segment(source,call))
            with self.subTest(source=name):self.assertEqual(absolute_writes,[])
        source=(root/'directory_io.py').read_text()
        tree=ast.parse(source)
        for call in ast.walk(tree):
            if isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute) and call.func.attr in {'mkdir','open'}:
                if isinstance(call.func.value,ast.Name) and call.func.value.id=='os':
                    literal_root=bool(call.args) and isinstance(call.args[0],ast.Constant) and call.args[0].value=='/'
                    self.assertTrue(literal_root or any(keyword.arg=='dir_fd' for keyword in call.keywords))
