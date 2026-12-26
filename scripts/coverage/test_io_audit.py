"""Static UNIT audit completeness; execute no inspected code, LLVM, Git or API."""
import ast
import inspect
from pathlib import Path, PurePath
import shutil
import tempfile
import unittest
from io_audit import scan, policy

ROOT = Path(__file__).resolve().parents[2]


def location(name, node):
    return (name, node.lineno, node.col_offset, node.end_lineno, node.end_col_offset)


def independent_source_inventory(root):
    """Use source AST and stdlib public APIs independently of the generator classifier."""
    path_apis = {name for name, member in inspect.getmembers(Path)
                 if not name.startswith('_') and callable(member) and not hasattr(PurePath, name)}
    stream_apis = {'read','read1','readall','readinto','readinto1','readline','readlines',
                  'write','writelines','seek','tell','truncate','flush','close','fileno','isatty'}
    os_fs = {'open','fdopen','read','write','stat','lstat','fstat','scandir','listdir','access','chmod',
             'fchmod','chown','utime','rename','replace','remove','unlink','mkdir','makedirs','rmdir',
             'removedirs','link','symlink','readlink','walk','fwalk','sendfile','copy_file_range',
             'truncate','ftruncate','fsync','getcwd'}
    os_path_fs = {'exists','lexists','isfile','isdir','islink','ismount','samefile',
                  'getsize','getmtime','getatime','getctime','realpath'}
    shutil_pure = {'get_archive_formats','get_unpack_formats','register_archive_format',
        'unregister_archive_format','register_unpack_format','unregister_unpack_format','ignore_patterns'}
    found, sources = {}, {}
    for path in sorted(root.glob('scripts/coverage/**/*.py')):
        if path.name.startswith(('test_','unit_')) or not path.is_file():
            continue
        name, text = str(path.relative_to(root)), path.read_text()
        sources[name] = text
        tree, aliases = ast.parse(text), {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for item in node.names: aliases[item.asname or item.name.split('.')[0]] = item.name if item.asname else item.name.split('.')[0]
            if isinstance(node, ast.ImportFrom) and node.module:
                for item in node.names: aliases[item.asname or item.name] = node.module+'.'+item.name
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call): continue
            expression = ast.unparse(node.func)
            first, separator, rest = expression.partition('.')
            resolved = aliases.get(first,first)+(separator+rest if separator else '')
            operation = node.func.attr if isinstance(node.func,ast.Attribute) else ''
            if isinstance(node.func,ast.Attribute) and isinstance(node.func.value,(ast.Dict,ast.List,ast.Set,ast.Tuple,ast.Constant)):
                continue
            namespace_fs = (resolved.startswith('shutil.') and resolved.rsplit('.',1)[-1] not in shutil_pure
                or resolved.startswith('os.path.') and resolved.rsplit('.',1)[-1] in os_path_fs
                or resolved.startswith('os.') and resolved.rsplit('.',1)[-1] in os_fs)
            if namespace_fs or resolved in {'open','builtins.open','io.open'} or operation in path_apis|stream_apis:
                found[location(name,node)] = node
    return found, sources


class FilesystemAuditTests(unittest.TestCase):
    def test_component_lookup_matches_pathlib_and_retains_physical_checks(self):
        from io_paths import CanonicalIO, _within
        from artifacts import InvalidEvidence
        root=Path('/catalog/agent')
        for path in (root,root/'file',root.parent,Path('/catalog/agent-2'),Path('/catalog/Agent')):
            self.assertEqual(_within(path,root),path.is_relative_to(root))
        with tempfile.TemporaryDirectory() as temporary:
            actual=Path(temporary).resolve()
            io=CanonicalIO([root],{root:actual})
            self.assertEqual(io.physical(root),actual)
            self.assertEqual(io.canonical(actual/'item'),root/'item')
            with self.assertRaises(InvalidEvidence):io.physical(Path('/catalog/agent-2/item'))
            (actual/'item').symlink_to(actual/'other')
            with self.assertRaises(InvalidEvidence):io.physical(root/'item')

    def test_actual_source_detection_matches_every_generated_call_not_a_fixed_count(self):
        expected, sources = independent_source_inventory(ROOT)
        rows = scan(ROOT)
        actual = {(row['file'],row['line'],row['column'],row['end_line'],row['end_column']):row for row in rows}
        self.assertEqual(len(actual),len(rows),'duplicate audit row')
        self.assertEqual(set(actual),set(expected),'omitted/extra filesystem or stream source call')
        for key,row in actual.items():
            node = expected[key]
            self.assertEqual(row['expression'],ast.get_source_segment(sources[row['file']],node))
            self.assertEqual(row['ast'],ast.dump(node,include_attributes=False))
            self.assertEqual(ast.dump(ast.parse(row['expression'],mode='eval').body,include_attributes=False),row['ast'])
            self.assertTrue(row['responsibility'])
            if row['file'].endswith('matrix/collector.py') and row['expression'].startswith('producer_id.replace('):
                self.assertIn('pure string',row['responsibility'])

    def test_every_actual_samefile_and_shutil_copy_has_source_and_responsibility(self):
        expected,sources = independent_source_inventory(ROOT)
        critical = {key:node for key,node in expected.items() if isinstance(node.func,ast.Attribute)
                    and node.func.attr in {'samefile','copy2','copyfile'}}
        self.assertTrue(critical)
        rows = {(row['file'],row['line'],row['column'],row['end_line'],row['end_column']):row for row in scan(ROOT)}
        for key,node in critical.items():
            self.assertIn(key,rows)
            source=key[0]
            expected_role='root/component/inode' if source.endswith('io_paths.py') else (
                'initial Mac' if source.endswith('capture_bundle.py') else (
                'container physical' if (source.endswith(('native/build.py','native/probe.py','native/presentation.py'))
                                         or '/native/focus/' in source) else 'host physical'))
            self.assertIn(expected_role,rows[key]['responsibility'])

    def test_aliases_copy_which_samefile_open_and_stream_are_detected_without_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve();path=root/'scripts/coverage/fixture_reader.py';path.parent.mkdir(parents=True)
            path.write_text("""from pathlib import Path as P
import shutil as fs
from shutil import copy2 as clone
from os import stat as metadata
from builtins import open as input_file
def fixture(p,q):
    p.samefile(q)
    fs.copyfile(p,q)
    P(p).copy(q)
    clone(p,q)
    metadata(p)
    fs.which('UNIT no executable')
    with input_file(p,'rb') as stream:
        stream.read()
    p.with_name('pure')
    {'UNIT':1}.copy()
""")
            rows=scan(root);expressions={row['expression'] for row in rows}
            for expression in ("p.samefile(q)","fs.copyfile(p,q)","clone(p,q)","metadata(p)",
                               "fs.which('UNIT no executable')","input_file(p,'rb')","stream.read()"):
                self.assertIn(expression,expressions)
            if hasattr(Path,'copy'):
                self.assertIn('P(p).copy(q)',expressions)
            self.assertNotIn("p.with_name('pure')",expressions)
            self.assertNotIn("{'UNIT':1}.copy()",expressions)
            expected,_=independent_source_inventory(root)
            self.assertEqual(set(expected),{(r['file'],r['line'],r['column'],r['end_line'],r['end_column']) for r in rows})

    def test_io_method_single_definition_retains_the_previous_active_ast(self):
        relative=Path('scripts/coverage/matrix/io_paths.py')
        current=ast.parse((ROOT/relative).read_text())
        previous=ast.parse((ROOT/'scripts/coverage/fixtures/legacy/io_paths-v3.py.txt').read_text())
        definitions=[node for node in current.body if isinstance(node,ast.FunctionDef) and node.name=='io_method']
        active=[node for node in previous.body if isinstance(node,ast.FunctionDef) and node.name=='io_method'][-1]
        self.assertEqual(len(definitions),1)
        self.assertEqual(ast.dump(definitions[0],include_attributes=False),ast.dump(active,include_attributes=False))

    def test_production_audit_scope_has_no_duplicate_top_level_definitions(self):
        for path in ROOT.glob('scripts/coverage/**/*.py'):
            if path.name.startswith(('test_','unit_')) or not path.is_file(): continue
            definitions=[node.name for node in ast.parse(path.read_text()).body
                         if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))]
            with self.subTest(source=path.relative_to(ROOT)):
                self.assertEqual(len(definitions),len(set(definitions)))
