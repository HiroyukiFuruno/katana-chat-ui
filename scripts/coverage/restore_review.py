"""Verify delivered Root pin documents from restored bytes; no admission fallback."""
import hashlib
import stat
from pathlib import Path
from common import require,sha256
from io_paths import safe_components,canonical_path
from safe_bundle import unique_json,LIMITS


def merged_files(restored,root):
    merged={};root=safe_components(Path(root).absolute())
    for bundle in restored.values():
        for canonical,record in bundle['files'].items():
            canonical_path(canonical)
            physical=safe_components(Path(record['physical']))
            require(physical.is_relative_to(root) and physical.is_file(),'restored file outside staging root')
            require(sha256(physical)==record['sha256']
                    and physical.stat().st_size==record['size']
                    and ('100755' if physical.stat().st_mode&0o100 else '100644')==record['mode'],'restored file changed')
            if canonical in merged:
                prior=merged[canonical]
                require((prior['sha256'],prior['mode'],prior['size'])==(record['sha256'],record['mode'],record['size']),
                        'canonical file has different producer identities')
            else:merged[canonical]=record
    return merged


def verify_root_documents(restored,pins,root,candidate_head,pr):
    require(set(pins)=={'review_receipt','anchor','source_snapshot','plan'},'Root external pins absent')
    files=merged_files(restored,root)
    receipts=[(path,record) for path,record in files.items() if record['sha256']==pins['review_receipt']]
    require(len(receipts)==1,'Root review receipt not delivered uniquely')
    receipt_path,record=receipts[0]
    require(Path(record['physical']).stat().st_size<=LIMITS.manifest,'Root receipt metadata size limit')
    review=unique_json(Path(record['physical']).read_bytes())
    from required_policy import REVIEW_FIELDS
    from github_binding import PR_URL,positive_id
    positive_id(pr)
    require(set(review)==REVIEW_FIELDS and set(review['reviews'])=={'anchor','plan'}
            and review['draft_pr']==PR_URL+str(pr),'Root review schema/PR differs')
    require(review['schema']=='root-coverage-review-v1' and review['candidate_head']==candidate_head
            and review['scope']=='workspace/all-features'
            and review['required_producers']==['mac-workspace-all-features','native'],'Root review candidate/scope differs')
    for name,reference in review['reviews'].items():
        require(set(reference)=={'path','sha256'} and reference['path'] in files
                and files[reference['path']]['sha256']==reference['sha256']
                and files[reference['path']]['size']>0,'Root independent review evidence missing: '+name)
    documents={'review_receipt':receipt_path}
    for name in ('anchor','source_snapshot','plan'):
        reference=review[name]
        require(set(reference)=={'path','sha256'} and reference['sha256']==pins[name]
                and reference['path'] in files and files[reference['path']]['sha256']==pins[name],
                'Root pinned document absent or changed: '+name)
        documents[name]=reference['path']
    require(merged_files(restored,root)==files,'Root documents changed during verification')
    return {'schema':'coverage-restored-review-v1','candidate_head':candidate_head,
            'documents':documents,'external_pins':dict(pins),'formal_admission':False}
