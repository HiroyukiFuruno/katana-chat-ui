"""Existing Codex cloud rounds can complete as review objects or issue receipts."""
import re
from common import require
from chain_context import PREFIX,exact_sha
from attempt_binding import instant
from safe_bundle import unique_json

BOT_LOGIN='chatgpt-codex-connector[bot]'
BOT_ID=199175422
RECEIPT='<!-- codex-review-receipt:v1 -->'
SUMMARY='<!-- codex-review-state:v1 '


def bot(row):
    user=row['user'];return type(user['id']) is int and user['id']==BOT_ID and user['login']==BOT_LOGIN


def all_pages(client,endpoint):
    rows=[];finished=False
    for page in range(1,101):
        values=client.page(endpoint,page)
        require(isinstance(values,list) and len(values)<=100,'cloud evidence page differs')
        rows+=values
        if len(values)<100:finished=True;break
    require(finished and len({row['id'] for row in rows})==len(rows),'cloud evidence pages incomplete/duplicate')
    require(all(type(row['id']) is int and row['id']>0 for row in rows),'cloud evidence ID differs')
    return rows


def completed(client,number,head):
    exact_sha(head);base=PREFIX+'/issues/'+str(number)
    comments=all_pages(client,base+'/comments');reviews=all_pages(client,PREFIX+'/pulls/'+str(number)+'/reviews')
    triggers=sorted([row for row in comments if row['body'].strip()=='@codex review'],key=lambda row:(instant(row['created_at']),row['id']))
    responses=[];summaries=[]
    for row in comments:
        if not bot(row):continue
        body=row['body']
        if SUMMARY in body:
            values=re.findall(r'<!-- codex-review-state:v1 (.*?) -->',body,re.DOTALL)
            require(len(values)==1,'ambiguous mutable Codex summary')
            state=unique_json(values[0].encode())['code_review']
            if state['commit_sha']==head:summaries.append((instant(row['updated_at']),state,row['id']))
        if not body.startswith(RECEIPT):continue
        require("Codex Review: Didn't find any major issues." in body,'unknown Codex completed-receipt format')
        commits=re.findall(r'\*\*Reviewed commit:\*\* `([0-9a-f]{7,64})`',body)
        require(len(commits)==1,'Codex completed receipt has ambiguous reviewed commit')
        short=commits[0]
        if not head.startswith(short):continue
        resolved=client.get(PREFIX+'/commits/'+short)
        require(resolved['sha']==head,'short reviewed commit does not resolve uniquely to final H')
        responses.append({'kind':'issue-comment','id':row['id'],'at':row['created_at'],'commit':head})
    for row in reviews:
        if not bot(row) or row['commit_id']!=head or row['state'] in {'PENDING','DISMISSED'}:continue
        require(row['state'] in {'COMMENTED','APPROVED'},'final-H cloud review requests changes')
        require(row['submitted_at'],'cloud review is not completed')
        responses.append({'kind':'review','id':row['id'],'at':row['submitted_at'],'commit':head})
    rounds={}
    for response in sorted(responses,key=lambda row:(instant(row['at']),row['id'])):
        possible=[row for row in triggers if instant(row['created_at'])<=instant(response['at'])]
        require(possible,'completed cloud response has no existing review trigger')
        request=possible[-1];rounds[request['id']]=dict(response,trigger_id=request['id'])
    require(len(rounds)>=2,'two independent completed cloud rounds on final H are required')
    if summaries:
        _,latest,_=max(summaries,key=lambda row:(row[0],row[2]))
        require(latest['status']=='completed' and latest['has_unresolved_findings'] is False,'latest final-H cloud review is not complete/triaged')
    return {'head':head,'rounds':list(rounds.values()),'summary_comment_ids':[row[2] for row in summaries],
        'summary_counted_as_round':False,'root_final_triage_performed_by_this_validator':False}
