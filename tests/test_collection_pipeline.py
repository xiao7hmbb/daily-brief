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
    def test_reference_offer_display_only(self):
        a=dict(category='消费折扣',title='[Newegg] Laptop $750 (was $1000)',source='RedFlagDeals',
               url='https://forums.redflagdeals.com/fixture',published=NOW.isoformat(),aggregated=False)
        r=deals.reference_offer(a,NOW,policy.score)
        self.assertTrue(r['deal']['reference_only'])
        self.assertFalse(r['deal']['verified'])
        self.assertEqual(r['deal']['price'],750)
        self.assertEqual(r['deal']['retailer'],'Newegg Canada')
        self.assertEqual(policy.select([r],lambda x,y:x==y),[r])
        self.assertFalse(price_history.eligible_observation(r))
        with tempfile.TemporaryDirectory() as t,patch.object(price_history,'META',Path(t)/'meta.json'),patch.object(price_history,'DAILY',Path(t)/'daily'):
            h={};db=price_history.collect(h,[r],NOW)
            self.assertEqual(h,{})
            self.assertNotIn('history_key',r['deal'])
            self.assertEqual(db['observed_listings'],0)
        audit=deal_diagnostics.audit([r],[r],{})
        self.assertEqual(audit['sources']['RedFlagDeals']['reference_selected'],1)
    def test_reference_rejection(self):
        a=dict(category='消费折扣',title='Laptop C$85 (was C$100)',source='Example Canada',
               url='https://example.com/fixture',published=NOW.isoformat(),aggregated=True)
        self.assertIsNone(deals.reference_offer(a,NOW,policy.score))
        self.assertIsNone(deals.reference_offer(dict(a,title='Laptop US$50 (was US$100)'),NOW,policy.score))
        self.assertIsNone(deals.reference_offer(dict(a,title='Laptop C$50 (was C$100)',source='Lowvyn'),NOW,policy.score))
        self.assertIsNone(deals.reference_offer(dict(a,title='Laptop C$50 (was C$100) expired'),NOW,policy.score))
    def test_first_party_duplicate_preferred(self):
        a=dict(category='消费折扣',title='Laptop model A',source='Newegg Canada',url=URL,published=NOW.isoformat(),score=90,
               deal=dict(price=75,regular_price=100,saving_cad=25,reference_only=True))
        b=dict(a,score=50,deal=dict(price=80,regular_price=100,saving_cad=20,verified=True))
        self.assertEqual(policy.select([a,b],lambda x,y:x==y),[b])
    def test_explicit_merchant_coverage(self):
        self.assertEqual(set(deals.MERCHANT_QUERIES),set(supplemental_deals.DOMAINS))
        for merchant,query in deals.MERCHANT_QUERIES.items():
            self.assertIn(query,deals.SEARCHES)
            self.assertIn('site:'+supplemental_deals.DOMAINS[merchant][0],deals.SEARCHES[query])
        self.assertFalse(any('reddit.com' in url for _,url in deals.FEEDS))
    def test_grocery_queries_are_paused_without_removing_definitions(self):
        with patch.object(deals.edition_features,'GROCERIES_ENABLED',False):
            searches=deals.deal_searches()
            self.assertNotIn('No Frills grocery deals',searches)
            self.assertNotIn(deals.MERCHANT_QUERIES['Loblaws'],searches)
            self.assertIn(deals.MERCHANT_QUERIES['Costco Canada'],searches)
        with patch.object(deals.edition_features,'GROCERIES_ENABLED',True):
            self.assertIn('No Frills grocery deals',deals.deal_searches())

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
    def test_stale_rss_quote_is_not_a_new_daily_price(self):
        yesterday=NOW-dt.timedelta(days=1)
        a={'source':'Bidou','title':'Bread 500 g','url':'https://bidou.store/en/on/product/fixture','published':yesterday.isoformat(),
           'deal':{'kind':'Bidou RSS','price':3.99,'observed_at':yesterday.isoformat(),'retailer':'No Frills'}}
        with tempfile.TemporaryDirectory() as t,patch.object(price_history,'META',Path(t)/'meta.json'),patch.object(price_history,'DAILY',Path(t)/'daily'):
            h={};result=price_history.collect(h,[a],NOW)
            self.assertEqual(h,{})
            self.assertEqual(result['skipped_observations']['not a fresh local-day observation'],1)
    def test_published_deals_log_community_quotes_separately_and_keep_real_dates(self):
        import personal_index
        observed = NOW-dt.timedelta(days=1)
        lead = {'category':'消费折扣','source':'RedFlagDeals','title':'Example laptop',
                'url':'https://forums.redflagdeals.com/viewtopic.php?t=123',
                'published':observed.isoformat(),
                'deal':{'price':75,'currency':'CAD','kind':'Deal lead','reference_only':True}}
        merchant = dict(lead, source='Newegg Canada', url=URL, published=NOW.isoformat(),
                        deal={'price':80,'currency':'CAD','verified':True})
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            meta = root/'data/deal_price_meta.json'
            daily = root/'data/price_observations'
            with patch.object(price_history,'META',meta), patch.object(price_history,'DAILY',daily):
                history = {}
                report = price_history.record_published_deals(history,[merchant,lead],NOW)
                price_history.record_published_deals(history,[lead],NOW+dt.timedelta(days=1))
            reference_key = 'reference:'+price_history.listing_key(lead)
            merchant_key = price_history.listing_key(merchant)
            self.assertEqual(report,{'published_deals_recorded':2,'published_reference_quotes':1,'published_deals_skipped':0})
            self.assertEqual(history[reference_key],{'2026-12-03':75})
            self.assertEqual(history[merchant_key],{'2026-12-04':80})
            reference = json.loads((daily/'2026-12-03.json').read_text())[reference_key]
            self.assertTrue(reference['reference_only'])
            self.assertFalse(reference['verified'])
            self.assertEqual(reference['observed_at'],observed.isoformat())
            price_history.write(root/'data/deal_prices.json',history)
            (root/'site').mkdir()
            personal_index.build({'updated_at':NOW.isoformat()},root=root)
            self.assertEqual(list(json.loads((root/'site/price-index.json').read_text())['items']),[merchant_key])

    def test_prior_verified_price_preserved_on_rerun(self):
        def row(p,verified,time):
            return {'source':'Newegg Canada','title':'Example laptop','url':URL,'published':time,
                    'deal':{'price':p,'verified':verified,'observed_at':time}}
        a=row(100,True,NOW.isoformat())
        b=row(90,False,(NOW+dt.timedelta(minutes=1)).isoformat())
        with tempfile.TemporaryDirectory() as t,patch.object(price_history,'META',Path(t)/'meta.json'),patch.object(price_history,'DAILY',Path(t)/'daily'):
            h={};price_history.collect(h,[a],NOW)
            result=price_history.collect(h,[b],NOW+dt.timedelta(minutes=1))
            self.assertEqual(h[price_history.listing_key(a)]['2026-12-04'],100)
            self.assertEqual(result['retained_higher_priority'],1)
            self.assertNotIn('history_key',b['deal'])
    def test_incremental_selection_preserves_merchant_and_variant(self):
        def row(name,url,title,sku):
            return {'category':'消费折扣','title':title,'source':name,'url':url,'published':NOW.isoformat(),'score':90,
                    'deal':{'price':75,'regular_price':100,'saving_cad':25,'product_category':'Laptops','sku':sku}}
        a=row('Costco Canada','https://www.costco.ca/a','Laptop model A','111')
        b=row('Costco Canada','https://www.costco.ca/b','Laptop model A','111')
        c=row('Staples Canada','https://www.staples.ca/a','Laptop model A','111')
        d=row('Costco Canada','https://www.costco.ca/c','Laptop model A','222')
        out=policy.select([a,b,c,d],lambda x,y:x==y)
        self.assertEqual({id(x) for x in out},{id(a),id(c),id(d)})
        self.assertIn('duplicate',b['_selection_reason'])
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
