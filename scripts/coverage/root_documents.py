"""Existing Root technical evidence transported through same-repository Git blobs.

A blob locator never approves evidence: the Root comment and four external SHA256
pins remain authoritative, and all full matrix validators still have to pass.
"""
import base64
import hashlib
import re
from pathlib import Path
from common import require,sha256
from github_binding import REPOSITORY,digest
from io_paths import canonical_path,safe_components
from safe_bundle import LIMITS
from restore_review import verify_root_documents

DOCUMENT_KEYS={'review_receipt','anchor','source_snapshot','plan','anchor_review','plan_review'}


def blob_oid(raw):return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()


def validate_catalog(catalog,pins):
    require(isinstance(catalog,dict) and set(catalog)==DOCUMENT_KEYS,'all six Root documents required')
    paths=set();folded=set()
    for name,record in catalog.items():
        require(set(record)=={'path','sha256','size','blob_oid'},'Root blob record shape differs')
        path=str(canonical_path(record['path']))
        require(path not in paths and path.casefold() not in folded,'Root document path alias')
        paths.add(path);folded.add(path.casefold());digest(record['sha256'])
        require(type(record['size']) is int and 0<record['size']<=LIMITS.manifest,'Root document size limit')
        require(isinstance(record['blob_oid'],str) and re.fullmatch('[0-9a-f]{40}',record['blob_oid']),'exact Git blob OID required')
        if name in pins:require(record['sha256']==pins[name],'Root blob differs from external pin: '+name)
    require(set(pins)=={'review_receipt','anchor','source_snapshot','plan'},'all four Root pins required')


def read_blob(client,record):
    response=client.get('/repos/'+REPOSITORY+'/git/blobs/'+record['blob_oid'])
    require(response['sha']==record['blob_oid'] and response['encoding']=='base64'
            and type(response['size']) is int and response['size']==record['size'],'primary Git blob metadata differs')
    encoded=response['content']
    require(isinstance(encoded,str) and len(encoded)<=((LIMITS.manifest+2)//3)*4+100000,'encoded Root blob size limit')
    raw=base64.b64decode(encoded.replace('\n',''),validate=True)
    require(len(raw)==record['size'] and hashlib.sha256(raw).hexdigest()==record['sha256']
            and blob_oid(raw)==record['blob_oid'],'Root Git blob bytes differ')
    return raw


def deliver_documents(client,binding,parent):
    catalog=binding['documents'];validate_catalog(catalog,binding['external_pins'])
    files={}
    with parent.child('root-documents') as directory:
        for index,(name,record) in enumerate(sorted(catalog.items())):
            raw=read_blob(client,record);filename=str(index).zfill(8)
            with directory.create_file(filename) as output:output.write(raw)
            files[record['path']]={'physical':str(directory.path/filename),'sha256':record['sha256'],
                'size':record['size'],'mode':'100644'}
    bundle={'schema':'coverage-root-document-delivery-v1','files':files,'formal_admission':False}
    # receiptが独立review二件と残り三つの外部pinを結ぶ。
    result=verify_root_documents({'root-documents':bundle},binding['external_pins'],parent.path,
                                  binding['candidate_head'],binding['pr'])
    require(result['documents']=={name:catalog[name]['path'] for name in result['documents']},'Root document roles differ')
    return bundle


def verify_documents(binding,bundle,root):
    catalog=binding['documents'];validate_catalog(catalog,binding['external_pins'])
    require(bundle['schema']=='coverage-root-document-delivery-v1' and set(bundle['files'])=={r['path'] for r in catalog.values()},'Root document delivery closure differs')
    for record in catalog.values():
        current=bundle['files'][record['path']]
        require(current['sha256']==record['sha256'] and current['size']==record['size'] and current['mode']=='100644','Root document delivery identity differs')
        path=safe_components(canonical_path(current['physical']))
        require(path.is_relative_to(root/'root-documents') and sha256(path)==record['sha256']
                and blob_oid(path.read_bytes())==record['blob_oid'],'Root delivered blob changed')
    result=verify_root_documents({'root-documents':bundle},binding['external_pins'],root,binding['candidate_head'],binding['pr'])
    require(result['documents']=={name:catalog[name]['path'] for name in result['documents']},'Root document roles differ')
    return result
