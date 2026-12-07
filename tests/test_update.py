import sys, unittest, datetime as dt, json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import update as u
class TestNews(unittest.TestCase):
 def test_feed(self):
  now=dt.datetime(2026,12,3,tzinfo=dt.timezone.utc)
  xml=b'<rss><channel><item><title>New AI chip - Test</title><source>Test</source><pubDate>Wed, 02 Dec 2026 19:00:00 GMT</pubDate><link>https://example.com/a</link></item><item><title>Old news</title><pubDate>Sun, 01 Nov 2026 19:00:00 GMT</pubDate><link>https://example.com/b</link></item></channel></rss>'
  x=u.parse_feed(xml,'AI 与科技','Google News',True,now)
  self.assertEqual(len(x),1);self.assertEqual(x[0]['title'],'New AI chip');self.assertEqual(x[0]['source'],'Test')
 def test_dedup(self):self.assertTrue(u.similar('New chip announcement','New chip announcement!'))
 def test_gold_conversion(self):
  from unittest.mock import patch
  data={'xau':{'price':4000*7/31.1034768,'currency':'CNY','unit':'gram'},'spot_usd_oz':4000,'fx_rate':7,'updated_at':'2026-12-03T00:00:00Z'}
  with patch.object(u,'get',return_value=json.dumps(data).encode()):self.assertAlmostEqual(u.gold(None)['cny_g'],900.22,places=2)
 def test_source_filter(self):
  self.assertFalse(u.relevant('AI 与科技','Billing & Payment | OpenAI Help Center','OpenAI Help Center'))
  self.assertFalse(u.relevant('加拿大移民','Canadian funding for Ukraine','Canada.ca'))
  self.assertTrue(u.relevant('加拿大移民','IRCC updates spousal sponsorship','Canada.ca'))
 def test_public_description(self):
  now=dt.datetime(2026,12,3,tzinfo=dt.timezone.utc)
  xml=b'<rss><channel><item><title>AI chip announced</title><description>A chip announcement from the publisher.</description><pubDate>Wed, 02 Dec 2026 19:00:00 GMT</pubDate><link>https://example.com/a</link></item></channel></rss>'
  x=u.parse_feed(xml,'AI 与科技','Test',False,now)
  self.assertEqual(len(x),1)
  self.assertEqual(x[0]['summary'],'A chip announcement from the publisher.')
 def test_archive(self):
  import tempfile
  from unittest.mock import patch
  with tempfile.TemporaryDirectory() as directory:
   with patch.object(u,'ARCHIVE',Path(directory)):
    d={'mode':'live','updated_at':'2026-12-02T18:00:00Z','articles':[{'title':'Test'}],'gold':{'cny_g':789.0}}
    u.archive_snapshot(d)
    self.assertTrue((Path(directory)/'2026-12-03.json').exists())
    d['updated_at']='2026-12-03T18:00:00Z'
    u.archive_snapshot(d)
    idx=u.archive_index()
    self.assertEqual([x['date'] for x in idx],['2026-12-04','2026-12-03'])
    self.assertEqual(idx[0]['gold'],789.0)
    self.assertEqual(idx[0]['count'],1)
 def test_archive_multiple_versions_same_day(self):
  import tempfile
  from unittest.mock import patch
  with tempfile.TemporaryDirectory() as directory:
   with patch.object(u,'ARCHIVE',Path(directory)):
    first={'mode':'live','updated_at':'2026-12-05T00:15:00.123456Z','articles':[{'title':'First'}]}
    second=dict(first,updated_at='2026-12-05T01:15:00.654321Z',articles=[{'title':'Second'}])
    u.archive_snapshot(first);u.archive_snapshot(second);u.archive_snapshot(second)
    idx=u.archive_index()
    self.assertEqual(len(idx),1)
    versions=idx[0]['versions']
    self.assertEqual(len(versions),2)
    self.assertEqual([v['updated_at'] for v in versions],[second['updated_at'],first['updated_at']])
    self.assertEqual([v['latest'] for v in versions],[True,False])
    self.assertEqual(json.loads((Path(directory)/versions[1]['path']).read_text())['articles'][0]['title'],'First')
    self.assertEqual(json.loads((Path(directory)/'2026-12-05.json').read_text())['articles'][0]['title'],'Second')
    self.assertEqual(len(u.archive_index()[0]['versions']),2)
    final=dict(second,articles=[{'title':'Second'},{'title':'A deal','category':'消费折扣'}])
    u.archive_snapshot(final)
    today=u.archive_index(keep_latest_for='2026-12-05')[0]
    self.assertEqual(today['news_count'],1)
    self.assertEqual(today['count'],2)
    self.assertEqual(len(today['versions']),1)
    self.assertEqual(len(list((Path(directory)/'versions/2026-12-05').glob('*.json'))),1)
    self.assertEqual(json.loads((Path(directory)/today['versions'][0]['path']).read_text()),final)
 def test_cad_fx(self):
  from unittest.mock import patch
  today=dt.datetime.now(u.TZ).date().isoformat()
  data={'observations':[{'d':today,'FXCNYCAD':{'v':'0.2140'}}]}
  with patch.object(u,'get',return_value=json.dumps(data).encode()):
   r=u.cad_fx(None);self.assertAlmostEqual(r['cad_cny'],4.6729,places=4);self.assertEqual(r['as_of'],today)
 def test_reader_license(self):
  from reader import official_license
  self.assertTrue(official_license({'source':'IRCC','url':'https://www.canada.ca/en/immigration-refugees-citizenship/news/2026/12/test.html'}))
  self.assertFalse(official_license({'source':'BBC','url':'https://www.bbc.co.uk/news/articles/abc'}))
 def test_reader_verbatim_rejected(self):
  from reader import acceptable_brief
  paragraph='The company announced a new product for enterprise customers this week. It is available to businesses in selected countries and has a focus on security. The company said more information will be released later this year. It has not given a final release date.'
  self.assertFalse(acceptable_brief(paragraph,paragraph))
 def test_base_stage_never_persists_raw_body(self):
  a={'url':'https://example.com/story','published':'2026-12-03','_feed_text':'third-party body'}
  old=dict(a,reader_kind='brief',reader_text='Cached original brief',reader_note='Test')
  result=u.base_reader_fields([a],[old])[0]
  self.assertNotIn('_feed_text',result)
  self.assertEqual(result['reader_text'],'Cached original brief')
 def test_base_stage_fallback(self):
  a={'url':'https://example.com/new','published':'2026-12-03','_feed_text':'temporary raw'}
  result=u.base_reader_fields([a],[])[0]
  self.assertEqual(result['reader_kind'],'summary')
  self.assertEqual(result['reader_text'],'')
  self.assertNotIn('_feed_text',result)
 def test_calendar_changes(self):
  from market import changes
  day=dt.date(2026,12,3)
  result=changes(110,day,{dt.date(2026,12,2):100,dt.date(2026,11,3):80,dt.date(2025,12,3):50})
  self.assertEqual(result['1d']['pct'],10)
  self.assertEqual(result['1m']['pct'],37.5)
  self.assertEqual(result['1y']['pct'],120)
 def test_cad_usd(self):
  from market import cad_quote
  day=dt.date(2026,12,3)
  result=cad_quote({day:{'cny':.2,'usd':1.4}},day)
  self.assertEqual(result['cad_cny'],5)
  self.assertAlmostEqual(result['cad_usd'],.7143,places=4)
 def test_historical_gold_uses_historical_fx(self):
  from market import gold_changes
  day=dt.date(2026,12,3);prev=day-dt.timedelta(days=1)
  data={'symbol':'XAUUSD','interval':'daily','points':[{'d':prev.isoformat(),'c':3100}]}
  current={'cny_g':3100*1.4/.2/31.1034768*1.1}
  v=gold_changes(lambda _:json.dumps(data).encode(),current,{prev:{'cny':.2,'usd':1.4}},day)
  self.assertAlmostEqual(v['1d']['pct'],10,places=3)
  self.assertNotIn('1y',v)
 def test_protected_terms(self):
  from translate_titles import protected_parts
  text='OpenAI brings Cursor and AI to AWS'
  self.assertEqual([s for keep,s in protected_parts(text) if keep],['OpenAI','Cursor','AI','AWS'])
 def test_usd_history(self):
  from market import cad_quote
  d=dt.date(2026,12,3)
  r=cad_quote({d:{'cny':.2,'usd':1.25},d-dt.timedelta(days=1):{'cny':.2,'usd':1.5}},d)
  self.assertEqual(r['usd_changes']['1d']['pct'],20)
 def test_topic_restrictions(self):
  import policy
  self.assertFalse(policy.eligible('美股','Wall Street bond funds rise','Reuters'))
  self.assertTrue(policy.eligible('美股','Nasdaq stocks rise','Reuters'))
  self.assertFalse(policy.eligible('温哥华房地产','Toronto housing sales','CBC'))
  self.assertTrue(policy.eligible('卡尔加里房地产','Calgary home sales','CREB'))
 def test_price_history(self):
  from deals import record
  history={}
  a=record(history,'sku1',100,'2026-12-01')
  self.assertNotIn('observed_low',a)
  b=record(history,'sku1',80,'2026-12-02')
  self.assertTrue(b['new_observed_low'])
  self.assertEqual(b['observed_low'],80)
  self.assertEqual(b['prior_observations'],1)
 def test_deal_normalization(self):
  from deals import normalize_product
  p=normalize_product({'sku':'12345678','name':'Apple iPad 128GB','salePrice':399,'regularPrice':499,'onlineAvailability':'InStock'})
  self.assertEqual(p['price'],399)
  self.assertEqual(p['stock'],'在线有货')
  self.assertIsNone(normalize_product({'sku':'12345678','name':'Apple iPad','salePrice':399,'isMarketplace':True}))
 def test_personal_and_world_separate(self):
  import policy
  a=[{'category':'消费折扣','title':'iPad deal','url':'https://example.com/deal','score':88,'deal':{'verified':True,'value_score':75}},{'category':'国际动态','title':'Global summit','url':'https://example.com/world','score':70}]
  result=policy.featured(a)
  self.assertEqual(result['personal'],[])
  self.assertEqual(result['global'],a[1]['url'])
 def test_separate_news_and_deals_budget(self):
  import policy
  from deal_categories import classify
  items=[]
  for n in range(60):
   c='消费折扣' if n<30 else 'AI 与科技'
   a={'category':c,'title':f'Laptop model {n}' if n<30 else f'Story {n}','source':f'Source {n%4}','published':'2026-12-03','url':f'https://example.com/{n}','score':90-n}
   if n<30:a['deal']={'price':500,'regular_price':600,'saving_cad':100}
   items.append(a)
  out=policy.select(items,lambda a,b:a==b)
  self.assertEqual(sum(a['category']=='消费折扣' for a in out),10)
  self.assertLessEqual(sum(a['category']=='AI 与科技' for a in out),3)
  self.assertEqual(classify('Gaming Laptop RTX 5060 16GB RAM'),'Laptops')
  self.assertEqual(classify('Adjustable laptop stand'),'Monitors & Accessories')
  self.assertEqual(classify('Ninja Air Fryer'),'Kitchen & Appliances')
  self.assertEqual(classify('Apple iPad Pro'),'Phones & Tablets')
  self.assertEqual(classify('Apple Pencil'),'Monitors & Accessories')
 def test_deal_filter(self):
  from deals import lead_eligible
  self.assertTrue(lead_eligible('iPad sale $399','MobileSyrup'))
  self.assertFalse(lead_eligible('iPad launches next year','MobileSyrup'))
  self.assertFalse(lead_eligible('Laptop deal sold out','RedFlagDeals'))
 def test_deal_reported_prices(self):
  from deals import reported_prices
  p=reported_prices('Air fryer - $39.98 (was $129.97)',source='RedFlagDeals')
  self.assertEqual(p['price'],39.98);self.assertEqual(p['saving_cad'],89.99)
  p=reported_prices('Laptop','Amazon.ca · Price: $1,199 | Was: $2,199.99 | Save $1,000.99','DealCanuck')
  self.assertEqual(p['saving_cad'],1000.99)
  p=reported_prices('Monitor','<b>$79.99</b> <del>$129.99</del> Save $50','DealCanuck')
  self.assertEqual(p['saving_cad'],50)
  p=reported_prices('Laptop','Now $500; save $100','DealCanuck')
  self.assertEqual(p['regular_price'],600)
  self.assertIsNone(reported_prices('Refurbished iPad 512GB',source='Best Buy Canada'))
  self.assertIsNone(reported_prices('Laptop $500',source='RedFlagDeals'))
  self.assertIsNone(reported_prices('Laptop $500 (was $600) Save $50',source='RedFlagDeals'))
  self.assertIsNone(reported_prices('Laptop $500 (was $600)',source='Newegg'))
  self.assertIsNone(reported_prices('Laptop starting at $500 (was $600)',source='DealCanuck'))
 def test_sports_excluded(self):
  self.assertFalse(u.relevant('国际动态','Major League Baseball locks out players amid battle over salary cap proposal','Reuters'))
  self.assertFalse(u.relevant('国际动态','NBA finals draw millions','BBC World'))
  self.assertTrue(u.relevant('国际动态','US Congress debates trade deal with China','Reuters'))
 def test_deal_page_amounts(self):
  from deals import page_amounts
  raw=b'<html><h1>Apple iPad Pro 512GB tablet</h1><div>$599.99 <del>$799.99</del> You save $200.00</div></html>'
  result=page_amounts(raw,'Apple iPad Pro 512GB tablet')
  self.assertEqual(result['price'],599.99);self.assertEqual(result['saving_cad'],200)
  self.assertIsNone(page_amounts(raw,'Totally different laptop Lenovo Yoga'))
 def test_chatgpt_supplement(self):
  from supplemental_deals import normalize
  from policy import score
  now=dt.datetime(2026,12,3,0,10,tzinfo=dt.timezone.utc)
  a=dict(title='Apple iPad Pro tablet',retailer='Costco Canada',url='https://www.costco.ca/product.html',currency='CAD',price=799,regular_price=999,saving_cad=200,availability='unknown',condition='new',observed_at='2026-12-03T00:00:00Z',evidence='Listed at $799, reference $999.')
  self.assertEqual(normalize(a,now,score)['deal']['saving_cad'],200)
  self.assertIsNone(normalize(dict(a,saving_cad=500),now,score))
  self.assertIsNone(normalize(dict(a,url='https://example.com/product'),now,score))
  self.assertIsNone(normalize(dict(a,observed_at='2026-12-02T00:00:00Z'),now,score))
  self.assertIsNone(normalize(dict(a,availability='out_of_stock'),now,score))
 def test_deal_source_diversity(self):
  import policy
  rows=[]
  for n in range(20):
   name='Best Buy Canada' if n<19 else 'Costco Canada'
   rows.append({'category':'消费折扣','title':f'Laptop model {n}','source':name,'published':'2026-12-03','url':f'https://example.com/{n}','score':99-n,'deal':{'price':500,'regular_price':600,'saving_cad':100}})
  out=policy.select(rows,lambda a,b:a==b)
  self.assertTrue(any(a['source']=='Costco Canada' for a in out))
  self.assertEqual(len(out),10)
 def test_all_source_history(self):
  import tempfile
  from unittest.mock import patch
  from price_history import collect,listing_key,stats,valid_gtin
  now=dt.datetime(2026,12,3,11,tzinfo=dt.timezone.utc)
  def make(source,url,price):
   return dict(category='消费折扣',title='Apple iPad 128GB',source=source,url=url,published=now.isoformat(),deal=dict(price=price,regular_price=500,saving_cad=500-price,condition='new',stock='Stock unverified',observed_at=now.isoformat()))
  h={'bestbuy-ca:12345678:as listed':{'2026-12-02':400}}
  a=make('Costco Canada','https://www.costco.ca/product.html',399)
  b=make('DealCanuck','https://dealcanuck.ca/deals/12',379)
  self.assertNotEqual(listing_key(a),listing_key(b))
  with tempfile.TemporaryDirectory() as tmp:
   with patch('price_history.META',Path(tmp)/'meta.json'),patch('price_history.DAILY',Path(tmp)/'daily'):
    r=collect(h,[a,b],now)
    self.assertEqual(r['observed_listings'],1)
    self.assertEqual(len(h),2)
    self.assertEqual(a['deal']['observations'],1)
    r=collect(h,[a,b],now)
    self.assertEqual(r['price_points'],2)
    self.assertEqual(a['deal']['observations'],1)
    self.assertNotIn('DealCanuck',r['by_source'])
    self.assertEqual(r['skipped_observations']['untrusted source'],1)
    self.assertEqual(len(json.loads((Path(tmp)/'daily'/'2026-12-03.json').read_text())),1)
  self.assertEqual(valid_gtin('036000291452'),'00036000291452')
  self.assertIsNone(valid_gtin('036000291453'))
  pts={(dt.date(2026,12,3)-dt.timedelta(days=i)).isoformat():100+i for i in range(6)}
  s=stats(pts,'2026-12-03',100)
  self.assertEqual(s['avg_30d'],103);self.assertEqual(s['avg_90d'],103);self.assertEqual(s['avg_365d'],103)
  self.assertEqual(s['observations'],6);self.assertTrue(s['new_observed_low'])
 def test_exact_cross_store_match(self):
  import tempfile
  from unittest.mock import patch
  from price_history import collect
  now=dt.datetime(2026,12,3,11,tzinfo=dt.timezone.utc)
  def a(name,url,p):
   return dict(title='Apple iPad 128GB',source=name,url=url,published=now.isoformat(),deal=dict(price=p,regular_price=600,saving_cad=600-p,condition='new',seller=name,retailer=name,gtin='036000291452',price_scope='unconditional',stock='Source reports in stock',observed_at=now.isoformat()))
  first=a('Costco Canada','https://www.costco.ca/a',399);second=a('Staples Canada','https://www.staples.ca/b',449)
  with tempfile.TemporaryDirectory() as tmp:
   with patch('price_history.META',Path(tmp)/'meta.json'),patch('price_history.DAILY',Path(tmp)/'daily'):
    collect({},[first,second],now)
    self.assertEqual(second['deal']['same_item_comparison']['difference'],50)
    first['deal']['condition']='refurbished';second['deal'].pop('same_item_comparison',None)
    collect({},[first,second],now)
    self.assertNotIn('same_item_comparison',second['deal'])
 def test_supplement_end_to_end_isolated(self):
  import tempfile
  from unittest.mock import patch
  from supplemental_deals import load
  from price_history import collect
  from policy import score
  now=dt.datetime(2026,12,3,0,10,tzinfo=dt.timezone.utc)
  row=dict(title='TEST FIXTURE iPad 128GB',retailer='Costco Canada',url='https://www.costco.ca/test-fixture.html',currency='CAD',price=399,regular_price=499,saving_cad=100,availability='unknown',condition='new',observed_at=now.isoformat(),evidence='Synthetic isolated test fixture, never publish.')
  with tempfile.TemporaryDirectory() as tmp:
   folder=Path(tmp);inbox=folder/'inbox.json'
   inbox.write_text(json.dumps(dict(version=1,generated_at=now.isoformat(),offers=[row,dict(row,saving_cad=999)])))
   offers,status=load(now,score,path=inbox)
   self.assertEqual(status['accepted'],1);self.assertEqual(status['rejected'],1)
   self.assertEqual(offers[0]['deal']['kind'],'ChatGPT search')
   h={}
   with patch('price_history.META',folder/'meta.json'),patch('price_history.DAILY',folder/'daily'):
    db=collect(h,offers,now)
   self.assertEqual(db['by_source'],{'Costco Canada':1})
   self.assertEqual(db['price_points'],1)
   ranked=u.rank(offers)
   self.assertEqual(len(ranked),1)
   self.assertEqual(ranked[0]['deal']['saving_cad'],100)
   self.assertEqual(ranked[0]['deal']['history_points'],[['2026-12-03',399]])
   data=dict(articles=ranked,updated_at=now.isoformat(),gold=None,fx=None,deal_status={'chatgpt':status,'price_database':db})
   with patch.object(u,'OUTPUT',folder/'index.html'),patch.object(u,'archive_index',return_value=[]):
    u.build(data)
   html=(folder/'index.html').read_text(encoding='utf-8')
   self.assertIn('TEST FIXTURE iPad 128GB',html)
   self.assertIn('ChatGPT search',html)
   self.assertIn('history_points',html)
 def test_shared_official_promotion_url(self):
  import tempfile
  from supplemental_deals import load
  from policy import score
  now=dt.datetime(2026,12,3,11,27,tzinfo=dt.timezone.utc)
  first=dict(title='DJI Mini drone bundle',retailer='Costco Canada',url='https://www.costco.ca/o/-/coupons',sku='12345',source_type='official_promotion',currency='CAD',price=399,regular_price=499,saving_cad=100,availability='unknown',condition='new',observed_at=now.isoformat(),expires_at='2026-12-07T00:00:00-05:00',offer_terms='Members only',evidence='Synthetic fixture, not a real product price.')
  second=dict(first,title='DJI Osmo action camera',sku='67890')
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'test.json'
   path.write_text(json.dumps(dict(version=1,generated_at=now.isoformat(),offers=[first,second,first,dict(first,sku=None)])))
   offers,status=load(now,score,path=path)
   self.assertEqual(status['accepted'],2)
   self.assertEqual(len(u.rank(offers)),2)
 def test_legacy_listing_key_stable(self):
  import hashlib
  from price_history import listing_key,canonical,normalize_title
  a=dict(source='DealCanuck',title='Example Air Fryer',url='https://dealcanuck.ca/deals/123',deal=dict(condition='unknown'))
  identity=['DealCanuck',canonical(a['url']),normalize_title(a['title']),'unknown','unknown','','unknown']
  self.assertEqual(listing_key(a),'listing:'+hashlib.sha256(json.dumps(identity,ensure_ascii=False).encode()).hexdigest()[:32])
 def test_strict_discount_before_bestbuy_capacity_cap(self):
  import policy
  categories=['Laptops','PC Components','Phones & Tablets','Monitors & Accessories']
  rows=[]
  for n in range(40):
   # Give 15%-off rows the highest scores. They must consume no quota.
   price=85 if n<12 else 80
   source='RedFlagDeals' if n==12 else 'Best Buy Canada'
   title=f'Fixture product {n}'
   if n==12:title='[Best Buy] '+title
   rows.append({'category':'消费折扣','title':title,'source':source,'published':'2026-12-03','url':f'https://example.com/strict/{n}','score':99-n,'deal':{'price':price,'regular_price':100,'saving_cad':100-price,'product_category':categories[n%len(categories)]}})
  same=lambda a,b:a==b
  for other in ([],[dict(rows[-1],source='Costco Canada',title='Independent retailer listing',url='https://example.com/other')]):
   with self.subTest(other_count=len(other)):
    out=policy.select(rows+other,same)
    self.assertEqual(len(out),20+len(other))
    self.assertEqual(sum(policy.bestbuy_offer(a) for a in out),20)
    self.assertTrue(all(a['deal']['merchant_discount_pct']>15 for a in out))
    self.assertIn(rows[12],out)
    self.assertTrue(all(a['_selection_reason']=='discount <=15%' for a in rows[:12]))
    self.assertTrue(any(a.get('_selection_reason')=='Best Buy section capacity cap (20%)' for a in rows))
 def test_reddit_discovery_not_rss(self):
  from deals import FEEDS,SEARCHES
  self.assertFalse(any('reddit.com' in url for name,url in FEEDS))
  for name in ('Amazon Canada deals','Staples Canada deals','Newegg Canada deals','Memory Express deals','Canada Computers deals'):
   self.assertIn(name,SEARCHES)
  from supplemental_deals import normalize
  from policy import score
  now=dt.datetime(2026,12,3,11,tzinfo=dt.timezone.utc)
  row=dict(title='Samsung 57 inch monitor',retailer='Canada Computers',url='https://www.canadacomputers.com/en/monitor',currency='CAD',price=100,regular_price=200,saving_cad=100,availability='unknown',condition='new',observed_at=now.isoformat(),evidence='Synthetic test only, never publish.',discovery_url='https://www.reddit.com/r/bapcsalescanada/comments/abc123/test/')
  a=normalize(row,now,score)
  self.assertEqual(a['source'],'Canada Computers')
  self.assertEqual(a['deal']['discovery_source'],'Reddit')
  self.assertEqual(a['url'],row['url'])
  self.assertNotIn('discovery_url',normalize(dict(row,discovery_url='https://example.com/r/bapcsalescanada/comments/abc123/'),now,score)['deal'])
  self.assertIsNone(normalize(dict(row,url=row['discovery_url']),now,score))
 def test_grocery_listings(self):
  from supplemental_deals import normalize
  from policy import score,offer_identity
  from deal_categories import classify
  from price_history import listing_key
  now=dt.datetime(2026,12,3,12,tzinfo=dt.timezone.utc)
  row=dict(title='Chicken nuggets 700 g',retailer='No Frills',url='https://www.nofrills.ca/en/collection/deals-centre',currency='CAD',price=5.99,regular_price=12,saving_cad=6.01,availability='unknown',condition='new',observed_at=now.isoformat(),evidence='Synthetic test only, never publish.',source_type='grocery_listing',package_size='700 g',price_unit='pack',location='Store-dependent',offer_terms='Confirm local price')
  a=normalize(row,now,score)
  self.assertEqual(a['deal']['product_category'],'Groceries')
  self.assertIsNone(normalize(dict(row,price_unit=''),now,score))
  self.assertIsNone(normalize(dict(row,retailer='Loblaws'),now,score))
  b=normalize(dict(row,title='Chicken nuggets 1 kg',package_size='1 kg'),now,score)
  self.assertNotEqual(offer_identity(a),offer_identity(b))
  self.assertNotEqual(listing_key(a),listing_key(b))
  self.assertEqual(classify('Breyers Vanilla Ice Cream 1410 ml'),'Groceries')
  self.assertEqual(classify('Raspberries 170 g'),'Groceries')
  for spelling in ('Yogurt', 'Yoghurt', 'Yogourt'):
   self.assertEqual(classify('Plain '+spelling+' 500 g'),'Groceries')
 def test_collection_diagnostics(self):
  from deal_diagnostics import audit,merchant
  from policy import select
  def row(source,title,price,idx):
   return dict(category='消费折扣',title=title,source=source,url='https://example.com/'+str(idx),published='2026-12-03',score=80,deal=dict(price=price,regular_price=100,saving_cad=100-price))
  a=row('RedFlagDeals','[Amazon.ca] Laptop model A',70,1)
  b=row('DealCanuck','Laptop model B',90,2)
  c=row('Walmart Canada','Laptop model A',65,3)
  selected=select([a,b,c],lambda x,y:x==y)
  result=audit([a,b,c],selected,{})
  self.assertEqual(merchant(a),'Amazon Canada')
  self.assertEqual(result['retailers']['Amazon Canada']['selected'],1)
  self.assertEqual(result['sources']['DealCanuck']['rejected']['discount <=15%'],1)
  self.assertEqual(result['selected'],2)
  self.assertEqual(result['retailers']['Unknown retailer']['candidates'],1)
 def test_supplement_import_reason(self):
  from supplemental_deals import normalize
  from policy import score
  why=[]
  self.assertIsNone(normalize({},dt.datetime(2026,12,3,tzinfo=dt.timezone.utc),score,why))
  self.assertEqual(why,['unsupported retailer, URL or title'])
 def test_independent_grocery_other_budgets(self):
  import policy
  from deal_categories import CATEGORIES
  def offer(cat,n,source='Costco Canada'):
   return dict(category='消费折扣',title=f'{cat} fixture {n}',source=source,url=f'https://example.com/{cat.replace(" ","-")}/{n}',published='2026-12-03',score=80,deal=dict(price=75,regular_price=100,saving_cad=25,product_category=cat))
  groceries=[offer('Groceries',n) for n in range(225)]
  other=[offer(cat,n) for cat,limit in CATEGORIES.items() if cat!='Groceries' for n in range(limit+2)]
  news=[dict(category='AI 与科技',title='News fixture',source='Reuters',url='https://example.com/news',published='2026-12-03',score=90)]
  def counts(rows):
   return (sum(a.get('deal',{}).get('product_category')=='Groceries' for a in rows),sum(a['category']=='消费折扣' and a['deal']['product_category']!='Groceries' for a in rows),sum(a['category']!='消费折扣' for a in rows))
  same=lambda a,b:a==b
  self.assertEqual(counts(policy.select(groceries+other+news,same)),(200,100,1))
  self.assertEqual(counts(policy.select(groceries+other[:3],same)),(200,3,0))
  self.assertEqual(counts(policy.select(groceries[:3]+other,same)),(3,100,0))
  bb=[offer('Laptops',n,'Best Buy Canada') for n in range(10)]
  self.assertEqual(counts(policy.select(groceries+bb,same)),(200,10,0))
 def test_supplement_more_than_200_rows(self):
  import tempfile
  from supplemental_deals import load
  from policy import score
  now=dt.datetime(2026,12,3,12,tzinfo=dt.timezone.utc)
  rows=[dict(title=f'Chicken nuggets 700 g fixture {n}',retailer='No Frills',url=f'https://www.nofrills.ca/en/fixture/{n}',currency='CAD',price=5,regular_price=10,saving_cad=5,availability='unknown',condition='new',observed_at=now.isoformat(),evidence='Synthetic fixture; not a real price.') for n in range(310)]
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'supplement.json';path.write_text(json.dumps(dict(version=1,generated_at=now.isoformat(),offers=rows)))
   offers,status=load(now,score,path=path)
   self.assertEqual(len(offers),310)
   self.assertEqual(status['input_limit_skipped'],0)
 def test_bidou_rss_conservative(self):
  from grocery_feeds import parse
  from policy import score,select
  from price_history import listing_key
  now=dt.datetime(2026,12,3,12,tzinfo=dt.timezone.utc)
  def entry(name,store,price,reg,expiry):
   return f'<item><title>{name}</title><link>https://bidou.store/en/on/product/test</link><retailer>{store}</retailer><price>{price}</price><regular_price>{reg}</regular_price><package_size>700 g</package_size><price_unit>pack</price_unit><pubDate>Thu, 03 Dec 2026 10:00:00 GMT</pubDate><valid_until>{expiry}</valid_until></item>'
  raw=('<rss><channel>'+entry('Chicken nuggets 700 g','No Frills','5.99','12.00','2026-12-09')+entry('Chicken nuggets 700 g','Metro','6.99','12.00','2026-12-09')+entry('Chicken breast 700 g','Metro','5.99','','2026-12-09')+entry('Chicken nuggets 700 g','Loblaws','5.99','12.00','2026-12-02')+'</channel></rss>').encode()
  result=parse(raw,now,score)
  self.assertEqual(result['items'],4)
  self.assertEqual(len(result['offers']),2)
  self.assertEqual(len(result['observations']),1)
  self.assertEqual(result['rejected']['expired offer'],1)
  self.assertNotEqual(listing_key(result['offers'][0]),listing_key(result['offers'][1]))
  self.assertEqual(len(select(result['offers']+result['observations'],lambda a,b:a==b)),2)
 def test_bidou_actual_rss_grammar(self):
  from grocery_feeds import parse
  from policy import score,select
  from price_history import listing_key
  now=dt.datetime(2026,12,3,12,tzinfo=dt.timezone.utc)
  def entry(title,desc):
   return f'<item><title>{title}</title><description>{desc}</description><link>https://bidou.store/en/on/product/fixture</link><pubDate>Thu, 03 Dec 2026 10:45:01 GMT</pubDate></item>'
  rows=[entry('COUNTRY HARVEST BREAD OR BAGELS, 450-650 G: $3.50 at Your Independent Grocer — −56 %','COUNTRY HARVEST BREAD OR BAGELS, 450-650 G — $3.50 (reg. $7.98) at Your Independent Grocer, until 2026-12-09. Price recorded by Bidou.'),entry('Schneiders Pepperettes: $5.00 at Superstore — −55 %','Schneiders Pepperettes — $5.00 (reg. $11.00) at Superstore, until 2026-12-09. Price recorded by Bidou.'),entry('Chicken nuggets 700 g: $5.00 at No Frills','Chicken nuggets 700 g — $5.00 (reg. $10.00) at No Frills, until 2026-12-02. Price recorded by Bidou.')]
  out=parse(('<rss><channel>'+''.join(rows)+'</channel></rss>').encode(),now,score)
  self.assertEqual(len(out['offers']),2)
  self.assertEqual(out['rejected']['expired offer'],1)
  self.assertEqual(out['offers'][0]['title'],'COUNTRY HARVEST BREAD OR BAGELS, 450-650 G')
  self.assertEqual(out['offers'][1]['deal']['price_unit'],'listed')
  self.assertEqual(len(select(out['offers'],lambda a,b:a==b)),2)
  self.assertNotEqual(listing_key(out['offers'][0]),listing_key(out['offers'][1]))
 def test_price_only_supplement(self):
  import tempfile
  from unittest.mock import patch
  import personal_index
  import price_history
  from supplemental_deals import load
  from policy import score
  now=dt.datetime(2026,12,3,12,tzinfo=dt.timezone.utc)
  row=dict(title='Ground Chicken',retailer='Farm Boy',url='https://www.farmboy.ca/weekly-flyer-specials/',currency='CAD',price=5.99,availability='unknown',condition='new',observed_at=now.isoformat(),evidence='Synthetic fixture only; not a real price.',source_type='grocery_listing',package_size='454 g',price_unit='pack',location='Toronto fixture',offer_terms='Test terms')
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'site').mkdir()
   path=root/'supplement.json'
   observations=[
    row,
    dict(row,price=6.49,price_unit='lb',package_size=None),
    dict(row,title='Anjou pears',price=4.49,price_unit='kg',package_size=None),
    dict(row,title='Anjou pears',price=3.49,price_unit='pack',package_size=None),
    dict(row,title='Anjou pears',price=3.49,price_unit='each',package_size='3–6 fruit'),
   ]
   path.write_text(json.dumps(dict(version=1,generated_at=now.isoformat(),offers=[],price_observations=observations)))
   obs=[];offers,status=load(now,score,path=path,price_only=obs)
   self.assertEqual(offers,[])
   self.assertEqual(len(obs),3)
   self.assertEqual(status['price_observations']['rejected'],{'missing grocery package':1,'ambiguous grocery package':1})
   self.assertTrue(all(a['deal']['regular_price'] is None for a in obs))
   self.assertEqual(obs[1]['deal']['package_size'],'Variable weight')
   history={};meta=root/'data/deal_price_meta.json';daily=root/'data/price_observations'
   with patch.object(price_history,'META',meta),patch.object(price_history,'DAILY',daily):
    ledger_status=price_history.collect(history,obs,now)
   self.assertEqual(ledger_status['observed_listings'],3)
   self.assertEqual(len(json.loads((daily/'2026-12-03.json').read_text())),3)
   price_history.write(root/'data/deal_prices.json',history)
   edition=dict(updated_at=now.isoformat(),deal_status={'price_database':ledger_status})
   with patch.object(personal_index.edition_features,'GROCERIES_ENABLED',False):
    hidden=personal_index.build(edition,root=root)
    self.assertEqual(set(hidden),set(history))
    self.assertEqual(json.loads((root/'site/price-index.json').read_text())['items'],{})
   with patch.object(personal_index.edition_features,'GROCERIES_ENABLED',True):
    personal_index.build(edition,root=root)
   items=json.loads((root/'site/price-index.json').read_text())['items']
   self.assertEqual({(x['title'],x['price_unit'],x['price']) for x in items.values()},{
    ('Ground Chicken','pack',5.99),('Ground Chicken','lb',6.49),('Anjou pears','kg',4.49),
   })
if __name__=='__main__':unittest.main()
