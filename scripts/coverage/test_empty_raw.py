"""Fake-only regressions: any unmocked process/network operation is forbidden."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).parent / "collector"))
from artifacts import InvalidEvidence,artifact
from llvm_tools import LLVM
from profiles import parse_records, validate_empty_raw_summary, verify_merge
SUMMARY = 'Instrumentation level: Front-end\nTotal functions: 0\nMaximum function count: 0\nMaximum internal block count: 0\nTotal number of blocks: 0\nTotal count: 0\nDetailed summary:\n0 blocks (0.00%) with count >= 0 account for 1% of the total counts.\n0 blocks (0.00%) with count >= 0 account for 10% of the total counts.\n0 blocks (0.00%) with count >= 0 account for 20% of the total counts.\n0 blocks (0.00%) with count >= 0 account for 30% of the total counts.\n0 blocks (0.00%) with count >= 0 account for 40% of the total counts.\n0 blocks (0.00%) with count >= 0 account for 50% of the total counts.\n0 blocks (0.00%) with count >= 0 account for 60% of the total counts.\n0 blocks (0.00%) with count >= 0 account for 70% of the total counts.\n0 blocks (0.00%) with count >= 0 account for 80% of the total counts.\n0 blocks (0.00%) with count >= 0 account for 90% of the total counts.\n0 blocks (0.00%) with count >= 0 account for 95% of the total counts.\n0 blocks (0.00%) with count >= 0 account for 99% of the total counts.\n0 blocks (0.00%) with count >= 0 account for 99.9% of the total counts.\n0 blocks (0.00%) with count >= 0 account for 99.99% of the total counts.\n0 blocks (0.00%) with count >= 0 account for 99.999% of the total counts.\n0 blocks (0.00%) with count >= 0 account for 99.9999% of the total counts.\n'
RECORD = "f\n# Func Hash:\n1\n# Num Counters:\n1\n# Counter Values:\n3\n"

def forbidden(*args, **kwargs):
    raise AssertionError("unmocked subprocess/socket forbidden")

class EmptyRawTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve(strict=True)
        self.profile = self.root / "input.profraw"
        self.profile.write_bytes(bytes.fromhex("8172666f72706cff0b00000000000000") + b"fake body")
        self.calls = []
        self.returncode = 0
        self.diagnostic = b""
        self.summary = SUMMARY
        self.text = ""
        self.mutate = False
        self.llvm = LLVM({"llvm_profdata": {"path": str(self.root / "UNIT-LLVM-NEVER-EXECUTED")}}, self.root)
        self.mock = patch("llvm_tools.subprocess.run", side_effect=self.fake_run)
        self.mock.start()
        self.addCleanup(self.mock.stop)
    def fake_run(self, argv, *, stdout, stderr, **kwargs):
        self.calls.append(list(map(str, argv)))
        if "merge" in argv:
            Path(argv[argv.index("--output") + 1]).write_bytes(b"fake indexed")
            value = ""
        else:
            value = self.summary if "--detailed-summary" in argv else self.text
        stdout.write(value.encode())
        stderr.write(self.diagnostic)
        if self.mutate and "--detailed-summary" in argv:
            self.profile.write_bytes(b"substituted")
        return subprocess.CompletedProcess(argv, self.returncode)
    def raw(self):
        return self.llvm.records(self.profile, "raw", raw=True)
    def test_raw_repeated_identity_requires_exact_single_file_llvm_sum(self):
        self.text = RECORD * 2
        with patch.object(self.llvm, "records", return_value={("f",1):(6,)}):
            self.assertEqual(LLVM.records(self.llvm,self.profile,"raw",raw=True), {("f",1):(6,)})
        self.assertIn("merge", self.calls[1])
    def test_duplicate_indexed_identity_still_forbidden(self):
        with self.assertRaises(InvalidEvidence): parse_records(RECORD * 2)
    def test_raw_repeated_identity_cannot_drop_counts(self):
        self.text = RECORD * 2
        with patch.object(self.llvm, "records", return_value={("f",1):(3,)}):
            with self.assertRaisesRegex(InvalidEvidence,"omitted/changed"):
                LLVM.records(self.llvm,self.profile,"raw",raw=True)
    def test_valid_zero_raw_preserved_and_audited(self):
        self.assertEqual(self.raw(), {})
        self.assertEqual(len(self.calls), 2)
        evidence = list(self.root.glob("*-validated-empty.json"))
        self.assertEqual(len(evidence), 1)
        self.assertEqual(json.loads(evidence[0].read_text())["raw"]["path"], str(self.profile))
        self.llvm.verify_outputs()
    def test_default_parse_remains_nonempty(self):
        with self.assertRaises(InvalidEvidence): parse_records("")
    def test_default_merged_inventory_remains_nonempty(self):
        with self.assertRaises(InvalidEvidence): self.llvm.records(self.profile, "merged")
        self.assertEqual(len(self.calls), 1)
    def test_indexed_empty_rejected(self):
        indexed = self.root / "input.profdata"
        indexed.write_bytes(b"indexed")
        with self.assertRaises(InvalidEvidence): self.llvm.records(indexed, "indexed", raw=True)
        self.assertEqual(len(self.calls), 1)
    def test_renamed_indexed_or_unknown_header_rejected(self):
        self.profile.write_bytes(b"indexed profile with raw filename")
        with self.assertRaises(InvalidEvidence): self.raw()
        self.assertEqual(len(self.calls), 1)
    def test_reject_previous_raw_format_even_with_empty_summary(self):
        self.profile.write_bytes(bytes.fromhex("8172666f72706cff0a00000000000000") + b"old format")
        with self.assertRaisesRegex(InvalidEvidence, "pinned LLVM 23"):
            self.raw()

    def test_nonempty_raw_uses_original_parser(self):
        self.text = RECORD
        self.assertEqual(self.raw(), {("f", 1): (3,)})
        self.assertEqual(len(self.calls), 1)
    def test_whitespace_not_empty(self):
        self.text = "\n"
        with self.assertRaises(InvalidEvidence): self.raw()
        self.assertEqual(len(self.calls), 1)
    def test_truncated_not_empty(self):
        self.text = "f\n# Func Hash:\n1\n"
        with self.assertRaises(InvalidEvidence): self.raw()
    def test_summary_nonzero_missing_duplicate_unknown_rejected(self):
        for summary in [SUMMARY.replace("Total functions: 0", "Total functions: 1"),
                        SUMMARY.replace("Total count: 0\n", ""),
                        SUMMARY + "Total functions: 0\n", SUMMARY + "Binary IDs: unknown\n",
                        SUMMARY.replace("0 blocks", "1 blocks", 1),
                        SUMMARY.replace("Front-end", "IR"), ""]:
            with self.subTest(summary=summary[:80]):
                with self.assertRaises(InvalidEvidence): validate_empty_raw_summary(summary)
    def test_mutation_rejected(self):
        self.mutate = True
        with self.assertRaises(InvalidEvidence): self.raw()
    def test_nonzero_tool_exit_rejected(self):
        self.returncode = 1
        with self.assertRaises(InvalidEvidence): self.raw()
    def test_tool_warning_rejected(self):
        self.diagnostic = b"warning: invalid raw"
        with self.assertRaises(InvalidEvidence): self.raw()
    def test_second_tool_failure_rejected(self):
        original = self.fake_run
        def fail_summary(argv, **kwargs):
            if "--detailed-summary" in argv: self.returncode = 1
            return original(argv, **kwargs)
        with patch("llvm_tools.subprocess.run", side_effect=fail_summary):
            with self.assertRaises(InvalidEvidence): self.raw()
    def test_merge_keeps_all_raw_paths_and_zero_addition(self):
        other = self.root / "other.profraw"
        other.write_bytes(b"nonempty")
        self.llvm.merge([artifact(self.profile), artifact(other)], "merge")
        self.assertEqual(self.calls[0][-2:], [str(self.profile), str(other)])
        nonempty = parse_records(RECORD)
        verify_merge([{}, nonempty], nonempty)
        with self.assertRaises(InvalidEvidence): verify_merge([{}, nonempty], {})
    def test_generated_evidence_mutation_rejected(self):
        self.raw()
        next(self.root.glob("*-validated-empty.json")).write_text("{}")
        with self.assertRaises(InvalidEvidence): self.llvm.verify_outputs()

if __name__ == "__main__":
    with patch("subprocess.run", side_effect=forbidden), patch("subprocess.Popen", side_effect=forbidden), patch("socket.socket", side_effect=forbidden), patch("socket.create_connection", side_effect=forbidden):
        unittest.main(verbosity=2)
