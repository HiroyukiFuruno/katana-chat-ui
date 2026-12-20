"""UNIT relocated raw-zero decoder; original canonical bytes are never rewritten."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from artifacts import InvalidEvidence
from io_paths import CanonicalIO,operation
from llvm_tools import LLVM
from test_empty_raw import SUMMARY


class MappedEmptyRawTests(unittest.TestCase):
    def exercise(self,mutation=False):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve(strict=True);canonical=root/'canonical';physical=root/'physical';physical.mkdir()
            (physical/'out').mkdir();raw=physical/'input.profraw'
            raw.write_bytes(bytes.fromhex('8172666f72706cff0b00000000000000')+b'UNIT fixture')
            io=CanonicalIO([str(canonical)],{str(canonical):str(physical)})
            calls=[]
            def official(argv,*,stdout,stderr,**kwargs):
                calls.append(argv);self.assertEqual(argv[0],str(physical/'llvm-profdata'))
                self.assertEqual(argv[-1],str(raw))
                stdout.write((SUMMARY if '--detailed-summary' in argv else '').encode())
                if mutation and '--detailed-summary' not in argv:raw.write_bytes(b'UNIT changed during official show')
                return subprocess.CompletedProcess(argv,0)
            llvm=LLVM({'llvm_profdata':{'path':str(canonical/'llvm-profdata')}},canonical/'out',io=io)
            with patch('llvm_tools.subprocess.run',side_effect=official):
                if mutation:
                    with self.assertRaises(InvalidEvidence):llvm.records(canonical/'input.profraw','raw',raw=True)
                    self.assertEqual(len(calls),1);return
                self.assertEqual(llvm.records(canonical/'input.profraw','raw',raw=True),{})
            llvm.verify_outputs();self.assertFalse(canonical.exists())
            evidence=next((physical/'out').glob('*-validated-empty.json'));record=json.loads(evidence.read_text())
            self.assertEqual(record['raw']['path'],str(canonical/'input.profraw'))
            self.assertTrue(record['official_zero_summary']['path'].startswith(str(canonical)))
            with operation(io),self.assertRaises(InvalidEvidence):LLVM({},canonical/'no-explicit-io')

    def test_relocated_raw_zero_retains_canonical_audit_and_physical_argv(self):self.exercise()
    def test_relocated_raw_change_after_first_show_is_rejected(self):self.exercise(True)
