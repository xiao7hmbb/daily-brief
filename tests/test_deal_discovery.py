import datetime as dt
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import deal_discovery as d

URL='https://www.newegg.ca/p/N82E16800000001'
NOW=dt.datetime(2026,12,4,1,tzinfo=dt.timezone.utc)

def fixture(price='79.99',regular='119.99',**changes):
    offer={'@type':'Offer','price':price,'priceCurrency':'CAD',
           'availability':'https://schema.org/InStock',
           'seller':{'name':'Newegg Canada'},
           'itemCondition':'https://schema.org/NewCondition',
           'priceSpecification':{'price':regular,'priceCurrency':'CAD',
                                 'priceType':'https://schema.org/StrikethroughPrice'}}
    offer.update(changes)
    obj={'@type':'Product','name':'Example 650W power supply','offers':offer}
    return '<script type="application/ld+json">'+json.dumps(obj)+'</script>'

class DiscoveryTests(unittest.TestCase):
    def test_links_only(self):
        self.assertEqual(list(d.lead_urls({'price':1,'history':[2,3],'links':[URL,URL,'https://evil.example/p/1','https://newegg.ca.evil.example/p/1']})),[URL])
    def test_explicit_merchant_quote(self):
        r=d.quote_from_html(fixture(),URL,NOW)
        self.assertEqual((r['price'],r['regular_price'],r['saving_cad']),(79.99,119.99,40))
        self.assertNotIn('expires_at',r)
        self.assertEqual(r['retailer'],'Newegg Canada')
    def test_currency(self):
        with self.assertRaises(ValueError):
            d.quote_from_html(fixture(priceCurrency='USD'),URL,NOW)
    def test_stock(self):
        with self.assertRaises(ValueError):
            d.quote_from_html(fixture(availability='https://schema.org/OutOfStock'),URL,NOW)
    def test_seller(self):
        with self.assertRaises(ValueError):
            d.quote_from_html(fixture(seller={'name':'Unknown third party'}),URL,NOW)
    def test_missing_reference(self):
        with self.assertRaises(ValueError):
            d.quote_from_html(fixture(priceSpecification=[]),URL,NOW)
    def test_exact_threshold(self):
        with self.assertRaises(ValueError):
            d.quote_from_html(fixture('85','100'),URL,NOW)
    def test_member_only(self):
        with self.assertRaises(ValueError):
            d.quote_from_html(fixture(validForMemberTier={'name':'Gold'}),URL,NOW)
    def test_expired(self):
        with self.assertRaises(ValueError):
            d.quote_from_html(fixture(priceValidUntil='2026-12-01'),URL,NOW)
    def test_current_date_only(self):
        r=d.quote_from_html(fixture(priceValidUntil='2026-12-05'),URL,NOW)
        self.assertNotIn('expires_at',r)
    def test_disabled_by_default(self):
        with patch.dict(os.environ,{},clear=True),patch.object(d,'request') as req:
            offers,status=d.collect(NOW,lambda *a,**k:0)
            self.assertEqual(offers,[])
            self.assertEqual(status['Lowvyn']['status'],'not authorized')
            self.assertEqual(status['Reddit']['status'],'not authorized')
            req.assert_not_called()
    def test_approved_lead_without_merchant_approval(self):
        with patch.dict(os.environ,{'LOWVYN_DISCOVERY_APPROVED':'1'},clear=True),patch.object(d,'lowvyn_leads',return_value=[(URL,None)]),patch.object(d,'request') as req:
            offers,status=d.collect(NOW,lambda *a,**k:0)
            self.assertEqual(offers,[])
            self.assertEqual(status['Lowvyn']['rejected']['retailer not approved'],1)
            req.assert_not_called()
    def test_independent_quote_only(self):
        with patch.dict(os.environ,{'LOWVYN_DISCOVERY_APPROVED':'1','DEAL_DISCOVERY_APPROVED_RETAILERS':'Newegg Canada'},clear=True),patch.object(d,'lowvyn_leads',return_value=[(URL,None)]),patch.object(d,'verify',side_effect=lambda u,n,a:d.quote_from_html(fixture(),u,dt.datetime.now(dt.timezone.utc))):
            offers,status=d.collect(NOW,lambda *a,**k:0)
            self.assertEqual(len(offers),1)
            self.assertEqual(offers[0]['deal']['price'],79.99)
            self.assertEqual(offers[0]['deal']['discovery_source'],'Lowvyn')
            self.assertEqual(status['Lowvyn']['accepted'],1)
    def test_robots_block(self):
        with patch.object(d,'request',return_value=('User-agent: *\nDisallow: /\n',{})) as req:
            with self.assertRaisesRegex(ValueError,'robots'):
                d.verify(URL,NOW,{'Newegg Canada'})
            self.assertEqual(req.call_count,1)
    def test_rpc_json_and_sse(self):
        obj={'jsonrpc':'2.0','id':3,'result':{'content':[]}}
        self.assertEqual(d.rpc_payload(json.dumps(obj),3),obj['result'])
        self.assertEqual(d.rpc_payload('event: message\ndata: '+json.dumps(obj)+'\n',3),obj['result'])

if __name__=='__main__':
    unittest.main()
