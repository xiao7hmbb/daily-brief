"""Regression tests for the independent collection pipeline."""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import collection_runtime, deals, deal_discovery, deal_diagnostics, price_history, supplemental_deals, update, policy

NOW=dt.datetime(2026,12,4,1,5,tzinfo=dt.timezone.utc)
URL='https://www.newegg.ca/p/N82E16800000001'

class PipelineTests(unittest.TestCase):
    def test_all_tasks_accounted_for_in_configured_order(self):
        tasks=[('search','one',''),('product','two',''),('feed','three','')]
        def job(t):
            if t[1]=='two':raise ValueError('fixture error')
            return [] if t[1]=='one' else [1]
        results,audit=collection_runtime.collect_tasks(tasks,job)
        self.assertEqual(list(results),[('search','one'),('feed','three')])
        self.assertEqual(list(audit),[t[:2] for t in tasks])
        self.assertEqual(audit[('search','one')]['status'],'completed')
        self.assertEqual(audit[('product','two')]['status'],'failed')
        self.assertEqual(audit[('product','two')]['error'],'ValueError')
    def test_explicit_merchant_coverage(self):
        self.assertEqual(set(deals.MERCHANT_QUERIES),set(supplemental_deals.DOMAINS))
        for merchant,query in deals.MERCHANT_QUERIES.items():
            self.assertIn(query,deals.SEARCHES)
            self.assertIn('site:'+supplemental_deals.DOMAINS[merchant][0],deals.SEARCHES[query])
        self.assertFalse(any('reddit.com' in url for _,url in deals.FEEDS))
    def test_quarantine_bad_batch(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'input.json';p.write_text(json.dumps({'version':1,'generated_at':'2026-12-04T01:04:15.577Z','offers':[{}]*36}))
            rows,status=supplemental_deals.load(NOW,policy.score,path=p)
            self.assertEqual(rows,[])
            self.assertEqual(status['status'],'quarantined')
            self.assertEqual(status['rejected'],36)
    def test_malformed_retailer_does_not_abort(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'input.json';p.write_text(json.dumps({'version':1,'generated_at':NOW.isoformat(),'offers':[{'retailer':[]},{}]}))
            rows,status=supplemental_deals.load(NOW,policy.score,path=p)
            self.assertEqual(status['rejected'],2)
            self.assertEqual(rows,[])
    def test_community_lead_never_enters_history(self):
        a={'source':'RedFlagDeals','title':'Example laptop','url':'https://forums.redflagdeals.com/test',
           'published':NOW.isoformat(),'deal':{'kind':'Deal lead','price':100}}
        self.assertFalse(price_history.eligible_observation(a))
        with tempfile.TemporaryDirectory() as t,patch.object(price_history,'META',Path(t)/'meta.json'),patch.object(price_history,'DAILY',Path(t)/'daily'):
            h={};result=price_history.collect(h,[a],NOW)
            self.assertEqual(h,{})
            self.assertEqual(result['observed_listings'],0)
    def test_verified_quote_beats_later_unverified_quote(self):
        def row(p,verified,time):
            return {'source':'Newegg Canada','title':'Example laptop','url':URL,'published':time,
                    'deal':{'price':p,'verified':verified,'observed_at':time}}
        a=row(100,True,NOW.isoformat())
        b=row(90,False,(NOW+dt.timedelta(minutes=1)).isoformat())
        with tempfile.TemporaryDirectory() as t,patch.object(price_history,'META',Path(t)/'meta.json'),patch.object(price_history,'DAILY',Path(t)/'daily'):
            h={};price_history.collect(h,[a,b],NOW)
            key=price_history.listing_key(a)
            self.assertEqual(h[key]['2026-12-04'],100)
    def test_index_lead_no_retailer_approval(self):
        with patch.dict(os.environ,{},clear=True),patch.object(deal_discovery,'request') as req:
            rows,status=deal_discovery.collect(NOW,policy.score,public_leads=[(URL,None)])
            self.assertEqual(rows,[])
            self.assertEqual(status['Public index']['rejected']['retailer not approved'],1)
            req.assert_not_called()
    def test_deal_not_reclassified_as_immigration_news(self):
        xml=b'<rss><channel><item><title>Immigration student laptop sale</title><pubDate>Fri, 04 Dec 2026 00:00:00 GMT</pubDate><link>https://example.com/a</link></item></channel></rss>'
        self.assertEqual(update.parse_feed(xml,'消费折扣','Example',False,NOW)[0]['category'],'消费折扣')
    def test_coverage_does_not_infer_success(self):
        q='Newegg Canada official index'
        result=deal_diagnostics.audit([],[],{'merchant_queries':{'Newegg Canada':q},'source_results':[{'name':q,'kind':'search','status':'failed','ok':False,'items':0}]})
        self.assertEqual(result['coverage']['Newegg Canada']['index_status'],'failed')
        self.assertFalse(result['coverage']['Newegg Canada']['chatgpt_reported'])
if __name__=='__main__':
    unittest.main()
