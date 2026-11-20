"""Export only after all four normally finished native roles exist."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'scripts/coverage'),str(ROOT/'scripts/coverage/matrix')]
from native_roles import ROLE_NAMES,PROBE_KINDS,validate_build_roles
from artifacts import require
from probe import export
OUT=Path('/artifacts')


def main():
    builds=json.loads((OUT/'build-results.json').read_text());validate_build_roles(builds)
    records=[json.loads((OUT/(kind+'-probe-result.json')).read_text()) for kind in PROBE_KINDS]
    require([r['role'] for r in records]==list(ROLE_NAMES),'native role/probe mismatch')
    require(all(r['normal_close'] is True and type(r['exit']) is int and r['exit']==0 for r in records),'native role not naturally finished')
    declared={p['path'] for r in records for p in r['profiles']}
    observed={str(p) for p in OUT.rglob('*.profraw')}
    require(len(declared)==sum(len(r['profiles']) for r in records) and observed==declared,'unknown/missing/duplicate native raw')
    export(records)


if __name__=='__main__':main()
