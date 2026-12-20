"""UNIT official CLI algorithm equivalence on fixtures; no LLVM measurement."""
from copy import deepcopy
import unittest
from common import InvalidEvidence
from cargo_gate import cli_threshold,U64
from coverage_data import strict_gate
from test_matrix import coverage


class CargoGateTests(unittest.TestCase):
    def fixture(self,counter=1):
        return coverage(counter),'/workspace',{'code.rs':'0'*64}

    def decode(self,value):
        return cli_threshold(value,'^/ignored/', '/workspace',{'code.rs':'0'*64})

    def test_full_and_below_hundred_keep_both_official_criteria(self):
        value,_,_=self.fixture();self.assertEqual(self.decode(value)['exit'],0)
        value,_,_=self.fixture(0);result=self.decode(value)
        self.assertEqual((result['exit'],result['lines_percent'],result['uncovered_line_union']),(1,0.0,1))
        self.assertFalse(strict_gate(value)['admission'])

    def test_regions_not_segment_flags_determine_cli_uncovered(self):
        value,_,_=self.fixture();value['data'][0]['functions'][0]['regions'][0][4]=0
        result=self.decode(value)
        self.assertEqual((result['lines_percent'],result['uncovered_line_union'],result['exit']),(100.0,1,1))
        self.assertTrue(strict_gate(value)['admission'])

    def test_region_overlap_cross_function_covered_subtraction_and_gaps(self):
        value,_,_=self.fixture();function=value['data'][0]['functions'][0]
        function['regions']=[[1,1,3,2,0,0,0,0],[8,1,9,2,0,0,0,0]]
        other=deepcopy(function);other['name']='other';other['regions']=[[2,1,3,2,1,0,0,0]]
        value['data'][0]['functions'].append(other)
        result=self.decode(value)
        self.assertEqual(result['uncovered_ranges'],{'/workspace/code.rs':[[1,1],[8,9]]})
        self.assertEqual(result['uncovered_line_union'],3)

    def test_first_filename_ignore_and_alias_keys_follow_official_algorithm(self):
        value,_,_=self.fixture();f=value['data'][0]['functions'][0];f['filenames']=['/ignored/foreign.rs'];f['regions'][0][4]=0
        self.assertEqual(self.decode(value)['uncovered_line_union'],0)
        f['filenames']=['/foreign/lib.rs']
        with self.assertRaises(InvalidEvidence):self.decode(value)
        f['filenames']=['/workspace/other.rs']
        with self.assertRaises(InvalidEvidence):self.decode(value)

    def test_unsigned_shape_percent_and_regex_fail_closed(self):
        for number in (True,-1,U64+1,1.0):
            value,_,_=self.fixture();value['data'][0]['functions'][0]['regions'][0][4]=number
            with self.subTest(number=number),self.assertRaises(InvalidEvidence):self.decode(value)
        value,_,_=self.fixture();value['data'][0]['totals']['lines']['percent']=float('nan')
        with self.assertRaises(InvalidEvidence):self.decode(value)
        value,_,_=self.fixture()
        for pattern in (r'\p{L}',r'\d',r'(?=x)',r'(a)\1','é',r'[a[b]]',r'a{,2}',r'[]a]'):
            with self.subTest(pattern=pattern),self.assertRaises(InvalidEvidence):cli_threshold(value,pattern,'/workspace',{'code.rs':'0'*64})

    def test_denominator_empty_does_not_claim_hundred(self):
        value,_,_=self.fixture()
        for item in [value['data'][0]['totals']['lines'],value['data'][0]['files'][0]['summary']['lines']]:item.update(count=0,covered=0,percent=0)
        self.assertEqual(self.decode(value)['exit'],1)

    def test_overflow_rejected_instead_of_inventing_wrapping_arithmetic(self):
        value,_,_=self.fixture();value['data'][0]['functions'][0]['regions']=[[1,1,1,2,U64,0,0,0],[1,1,1,2,1,0,0,0]]
        with self.assertRaises(InvalidEvidence):self.decode(value)

    def test_official_float_rounding_never_weakens_final_integer_gate(self):
        value,_,_=self.fixture()
        for lines in [value['data'][0]['totals']['lines'],value['data'][0]['files'][0]['summary']['lines']]:
            lines.update(count=2**53+1,covered=2**53,percent=100.0)
        self.assertEqual(self.decode(value)['exit'],0)
        self.assertFalse(strict_gate(value)['admission'])
