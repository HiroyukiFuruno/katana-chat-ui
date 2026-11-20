"""UNIT-only Mac measurement records, not actual CLI/profile/LLVM evidence."""
import json
from pathlib import Path
import sys
from common import artifact
from measurement_v2 import TRACE0,TRACE1
from unit_v7_fixture import FullUnitFixture,CODE_ROOT
from unit_v8_fixture import augment_mac


def complete_fixture(root):
    f=FullUnitFixture(Path(root),False);augment_mac(f,'b'*40,1,40)
    capture=json.loads(Path(f.anchor['baseline']['capture']['path']).read_text())
    run=json.loads(Path(capture['run']['path']).read_text());run['commands'].pop('mac-gate')
    guard=[sys.executable,'-I','-S','-B',str(CODE_ROOT/'scripts/coverage/source_guard.py'),'--source',str(f.workspace),'--','cargo']
    run.update(schema='complete-mac-measurement-v2',compiler=f.anchor['compiler'],output=str(f.origin),python=sys.executable,
        code_root=str(CODE_ROOT),started_at=min(c['started_at'] for c in run['commands'].values())-1,
        finished_at=max(c['finished_at'] for c in run['commands'].values())+1,quality_admission=False)
    for name,flags in [('trace0',TRACE0),('trace1',TRACE1)]:run['commands'][name]['argv']=guard+flags
    run['commands']['metadata']['argv']=guard+['metadata','--locked','--all-features','--no-deps','--format-version','1']
    run['commands']['json']['argv']=guard+['llvm-cov','report','--json','--output-path',str(f.origin/'coverage.json'),'--verbose']
    run['raw_freshness']={row['saved']:{'sha256':row['sha256'],'size':Path(row['saved']).stat().st_size,
        'original_mtime_ns':int((run['started_at']+1)*1e9)} for row in capture['files'] if row['saved'].endswith('.profraw')}
    capture['run']=f.file('measurement-run-v2.json',run)
    f.anchor['baseline']['capture']=f.file('measurement-capture-v2.json',capture)
    return f,run,capture
