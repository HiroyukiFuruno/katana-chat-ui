"""UNIT cloud round parser uses saved PR24 primary comment shapes, not live approval."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from artifacts import InvalidEvidence
from cloud_reviews import completed,all_pages
from chain_context import PREFIX
from chain_consume import pages

ROOT=Path(__file__).resolve().parents[2]


class SavedPrimary:
    def __init__(self):
        comments=json.loads((ROOT/'scripts/coverage/fixtures/legacy/pr24-comments.json').read_text())
        info=json.loads((ROOT/'scripts/coverage/fixtures/legacy/pr24-info.json').read_text())
        self.comments=deepcopy(comments['response']['value']['structuredContent']['comments'])
        self.head=info['response']['value']['structuredContent']['head_sha'];self.reviews=[];self.wrong_commit=False
    def page(self,endpoint,number):
        if number>1:return []
        if endpoint.endswith('/comments'):return deepcopy(self.comments)
        if endpoint.endswith('/reviews'):return deepcopy(self.reviews)
        raise AssertionError('unexpected UNIT primary page '+endpoint)
    def get(self,endpoint):
        assert endpoint==PREFIX+'/commits/'+self.head[:10]
        return {'sha':'f'*40 if self.wrong_commit else self.head}
    def second_final_round(self):
        trigger=deepcopy(self.comments[0]);trigger.update(id=10001,created_at='2026-11-06T05:50:00Z',updated_at='2026-11-06T05:50:00Z')
        receipt=deepcopy(next(row for row in self.comments if row['id']==6677976243));receipt.update(id=10002,created_at='2026-11-06T05:51:00Z',updated_at='2026-11-06T05:51:00Z')
        self.comments += [trigger,receipt]


class CloudReviewTests(unittest.TestCase):
    def test_historical_PR24_has_no_two_finalH_rounds_and_summary_is_not_a_second(self):
        client=SavedPrimary()
        with self.assertRaisesRegex(InvalidEvidence,'two independent'):completed(client,24,client.head)

    def test_same_bot_two_distinct_finalH_issue_receipt_rounds_are_accepted(self):
        client=SavedPrimary();client.second_final_round();result=completed(client,24,client.head)
        self.assertEqual(len(result['rounds']),2);self.assertFalse(result['summary_counted_as_round'])
        self.assertFalse(result['root_final_triage_performed_by_this_validator'])
        self.assertEqual({row['commit'] for row in result['rounds']},{client.head})

    def test_review_object_and_issue_receipt_for_one_trigger_count_once(self):
        client=SavedPrimary();user=next(row['user'] for row in client.comments if row['id']==6677976243)
        review={'id':9000,'user':user,'commit_id':client.head,'state':'COMMENTED','submitted_at':'2026-11-06T05:48:00Z'}
        client.reviews=[review]
        with self.assertRaisesRegex(InvalidEvidence,'two independent'):completed(client,24,client.head)
        client.second_final_round();client.comments.pop();client.reviews.append(dict(review,id=9001,submitted_at='2026-11-06T05:51:00Z'))
        result=completed(client,24,client.head);self.assertEqual(len(result['rounds']),2)

    def test_duplicated_response_oldH_wrong_prefix_resolution_or_actor_do_not_pass(self):
        client=SavedPrimary();client.second_final_round();client.comments.append(deepcopy(client.comments[-1]))
        with self.assertRaises(InvalidEvidence):completed(client,24,client.head)
        client=SavedPrimary();client.second_final_round();client.wrong_commit=True
        with self.assertRaises(InvalidEvidence):completed(client,24,client.head)
        client=SavedPrimary();client.second_final_round();client.comments[-1]['user']=dict(client.comments[-1]['user'],id=123)
        with self.assertRaises(InvalidEvidence):completed(client,24,client.head)

    def test_latest_currentH_summary_pending_or_unresolved_is_rejected(self):
        for mode in ('pending','findings'):
            client=SavedPrimary();client.second_final_round()
            row=next(v for v in client.comments if v['id']==6677777406)
            old='"status":"completed"' if mode=='pending' else '"has_unresolved_findings":false'
            new='"status":"in_progress"' if mode=='pending' else '"has_unresolved_findings":true'
            row['body']=row['body'].replace(old,new,1)
            with self.subTest(mode=mode),self.assertRaises(InvalidEvidence):completed(client,24,client.head)

    def test_both_cloud_and_outer_primary_pagination_caps_fail_closed(self):
        class Endless:
            def page(self,endpoint,page):return [{'id':page*100+i} for i in range(100)]
        with self.assertRaisesRegex(InvalidEvidence,'incomplete'):all_pages(Endless(),PREFIX+'/issues/24/comments')
        with self.assertRaisesRegex(InvalidEvidence,'incomplete'):pages(Endless(),PREFIX+'/commits/'+'a'*40+'/pulls','pull_requests')
