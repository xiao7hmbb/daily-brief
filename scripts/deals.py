"""Independent deal discovery and first-party product price tracking.

Public community feeds are discovery only. Product histories use same retailer
SKU, currency and condition; no cross-SKU or claimed list-price comparisons.
"""
import re, json, datetime as dt, math, urllib.parse, xml.etree.ElementTree as ET, concurrent.futures
from pathlib import Path
from statistics import mean
from html.parser import HTMLParser
ROOT=Path(__file__).resolve().parents[1]
HISTORY=ROOT/'data/deal_prices.json'
FEEDS=[('RedFlagDeals','https://forums.redflagdeals.com/feed/forum/9'),('r/bapcsalescanada','https://www.reddit.com/r/bapcsalescanada/new/.rss'),('MobileSyrup','https://mobilesyrup.com/feed/'),('iPhone in Canada','https://www.iphoneincanada.ca/feed/')]
DISCOVERY=[('DealCanuck','https://dealcanuck.ca/')]
SEARCHES={
 'Canadian tech deals':'(site:mobilesyrup.com OR site:iphoneincanada.ca OR site:dealcanuck.ca OR site:dealfeed.ca) (deal OR discount OR sale OR refurbished) (Canada OR Canadian OR Costco OR Amazon.ca OR Best Buy)',
 'Canadian PC deals':'(site:mobilesyrup.com OR site:iphoneincanada.ca OR site:forums.redflagdeals.com) (laptop OR iPad OR desktop OR mini PC OR graphics card OR SSD) (deal OR sale OR discount OR price)',
 'Canadian retailer deals':'(site:bestbuy.ca OR site:canadacomputers.com OR site:memoryexpress.com OR site:newegg.ca OR site:costco.ca OR site:apple.com/ca) (deal OR sale OR discount OR clearance OR refurbished)'}
PROMO=r'\b(deals?|discount\w*|sale|saving\w*|clearance|price drop|price cut|refurbished|open.box|coupon|off|offer\w*|promotion\w*)\b|\$\s*\d|\d+\s*%\s*off'
class FeedLinks(HTMLParser):
 def __init__(self):super().__init__();self.links=[]
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=='link' and 'alternate' in a.get('rel','').lower().split() and ('rss' in a.get('type','').lower() or 'atom' in a.get('type','').lower()) and a.get('href'):self.links.append(a['href'])
  elif tag=='a' and a.get('href') and re.search(r'(^|/)(rss|feed)(\.xml)?(?:[/?#]|$)',a['href'],re.I):self.links.append(a['href'])
def discover_feed(get,home):
 p=FeedLinks();p.feed(get(home).decode('utf-8',errors='replace'))
 for link in p.links:
  url=urllib.parse.urljoin(home,link)
  if urllib.parse.urlparse(url).scheme=='https' and urllib.parse.urlparse(url).hostname==urllib.parse.urlparse(home).hostname:return url
 raise ValueError('No public RSS feed discovered')
def search_url(q):
 return 'https://news.google.com/rss/search?'+urllib.parse.urlencode({'q':q+' when:2d','hl':'en-CA','gl':'CA','ceid':'CA:en'})
def lead_eligible(title,source):
 if re.search(BLOCK,title,re.I):return False
 return bool(re.search(TECH,title,re.I) and (source in ('RedFlagDeals','r/bapcsalescanada','DealCanuck') or re.search(PROMO,title,re.I)))

WATCH=['iPad','Apple Pencil','desktop gaming computer','gaming laptop','mini PC','laptop','graphics card','SSD']
TECH=r'\b(ipad|apple pencil|macbook|laptop|notebook|desktop|gaming pc|mini pc|computer|graphics card|gpu|rtx|radeon|ssd|nvme|ddr[45]|ram|monitor|processor|cpu|costco|air fryer|vacuum|appliance|apple tv|airpods|iphone|tablet|smartphone|phone plan|internet plan|headphones|earbuds|television|tv|router|keyboard|mouse|printer|power bank|grocer\w*|household|washer|dryer)\b'
BLOCK=r'\b(expired|oos|out of stock|sold out|megathread|discussion|wanted|coupon request|gift card resale)\b'
def num(value):
 try:
  x=float(value)
  return round(x,2) if math.isfinite(x) and x>0 else None
 except (ValueError,TypeError):return None
def load_history():
 try:return json.loads(HISTORY.read_text(encoding='utf-8'))
 except (OSError,ValueError):return {}
def save_history(d):
 HISTORY.parent.mkdir(parents=True,exist_ok=True)
 p=HISTORY.with_suffix('.tmp');p.write_text(json.dumps(d,ensure_ascii=False,separators=(',',':')),encoding='utf-8');p.replace(HISTORY)
def record(history,key,price,day):
 points=history.setdefault(key,{})
 prior={d:v for d,v in points.items() if d<day and num(v)}
 points[day]=price
 start=(dt.date.fromisoformat(day)-dt.timedelta(days=30)).isoformat()
 recent=[v for d,v in prior.items() if d>=start]
 out={'observations':len(points),'prior_observations':len(prior)}
 if prior:
  out['observed_low']=min([price]+list(prior.values()))
  out['new_observed_low']=price<min(prior.values())
  if len(recent)>=5:out['vs_30d_avg_pct']=round((price/mean(recent)-1)*100,2)
 else:out['history_status']='首次记录'
 return out
def parse_products(raw):
 d=json.loads(raw)
 items=d.get('products') or d.get('results') or []
 if isinstance(items,dict):items=items.get('products',[])
 if not isinstance(items,list):raise ValueError('Unexpected product list')
 return items
def products(get,query):
 url='https://www.bestbuy.ca/api/v3/products/search?'+urllib.parse.urlencode({'query':query,'lang':'en-CA','page':1,'pageSize':20})
 return parse_products(get(url))
def normalize_product(p):
 sku=str(p.get('sku') or p.get('productId') or '')
 title=p.get('name') or p.get('title')
 if not re.fullmatch(r'\d{8}',sku) or not isinstance(title,str) or not re.search(TECH,title,re.I):return None
 if re.search(BLOCK,title,re.I):return None
 price=num(p.get('salePrice'));regular=num(p.get('regularPrice'))
 if not price:return None
 seller=str(p.get('sellerName') or p.get('seller') or '')
 if seller and seller.lower() not in ('best buy','best buy canada','bestbuy','bestbuy canada'):return None
 if p.get('isMarketplace') is True or p.get('marketplace') is True:return None
 condition='open box' if re.search(r'open.box',title,re.I) else 'refurbished' if re.search(r'refurbished|renewed',title,re.I) else 'as listed'
 availability=p.get('onlineAvailability') or p.get('availability')
 if isinstance(availability,dict):availability=availability.get('status') or availability.get('availabilityStatus')
 status=str(availability or '').lower()
 if status in ('outofstock','out_of_stock','soldout','unavailable','out of stock','sold out'):stock='无货'
 elif status in ('instock','in_stock','available','in stock'):stock='在线有货'
 else:stock='库存未知'
 url='https://www.bestbuy.ca/en-ca/product/'+sku
 return {'sku':sku,'title':title,'price':price,'regular':regular,'condition':condition,'stock':stock,'url':url}
def collect(get,now,parse_feed,score):
 history=load_history();day=now.date().isoformat();articles=[];warnings=[];results={}
 def job(task):
  kind,name,url=task
  if kind=='discover':url=discover_feed(get,url)
  if kind=='search':return parse_feed(get(url),'消费折扣','Google News',True,now)
  if kind in ('feed','discover'):return parse_feed(get(url),'消费折扣',name,False,now)
  return products(get,name)
 tasks=[('feed',name,url) for name,url in FEEDS]+[('discover',name,url) for name,url in DISCOVERY]+[('search',name,search_url(q)) for name,q in SEARCHES.items()]+[('product',q,'') for q in WATCH]
 with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
  futures={pool.submit(job,t):t for t in tasks}
  for f in concurrent.futures.as_completed(futures):
   kind,name,_=futures[f]
   try:results[(kind,name)]=f.result()
   except Exception as ex:
    warnings.append(name+': '+type(ex).__name__+((' '+str(ex.code)) if hasattr(ex,'code') else ''))
 for (kind,name),entries in results.items():
  if kind=='product':continue
  for a in entries:
   title=a['title'];source=a['source']
   if not lead_eligible(title,source):continue
   # Exclude expired offers and stale Black Friday roundups when the date
   # in the headline has explicitly passed; otherwise show as unverified.
   if re.search(r'\b(ended|ends? november 30|ends? nov\.? 30)\b',title,re.I) and now.month==12:continue
   personal=100 if re.search(r'\b(ipad|apple pencil|desktop|laptop|mini pc|gaming pc|graphics card|rtx|ssd|macbook|computer)\b',title,re.I) else 85
   deal={'verified':False,'stock':'Price and stock unverified','relevance':personal,'value_score':60 if re.search(r'\b[3-9]\d\s*%\s*off\b',title,re.I) else 45,'observed_at':now.isoformat(),'kind':'Deal lead'}
   a['deal']=deal;a['score']=score('消费折扣',title,source,0,deal=deal);articles.append(a)
 seen=set();observed=0
 for q in WATCH:
  for raw in results.get(('product',q),[]):
   p=normalize_product(raw)
   if not p or p['sku'] in seen:continue
   seen.add(p['sku']);observed+=1
   stats=record(history,'bestbuy-ca:'+p['sku']+':'+p['condition'],p['price'],day)
   if p['stock']=='无货':continue
   discount=round((1-p['price']/p['regular'])*100,2) if p['regular'] and p['regular']>p['price'] else 0
   if discount<10 and not stats.get('new_observed_low'):continue
   value=max(45,min(92,40+discount)) if stats.get('prior_observations',0)<5 else min(100,max(45,50-stats.get('vs_30d_avg_pct',0)*1.5))
   if stats.get('new_observed_low'):value=max(value,75)
   deal=dict(stats,verified=True,price=p['price'],regular_price=p['regular'],merchant_discount_pct=discount,stock=p['stock'],condition=p['condition'],sku=p['sku'],currency='CAD',kind='商家报价',observed_at=now.isoformat(),relevance=100,value_score=value)
   # The listing price is confirmed from the retailer feed, availability may be unknown.
   if p['stock']!='在线有货':deal['value_score']=min(deal['value_score'],64)
   articles.append(dict(category='消费折扣',title=p['title'],source='Best Buy Canada',url=p['url'],published=now.isoformat(),score=score('消费折扣',p['title'],'Best Buy Canada',0,deal=deal),aggregated=False,deal=deal))
 save_history(history)
 print(f'Deals: {len(articles)} candidates; {observed} distinct retailer SKUs recorded; {len(warnings)} source errors',flush=True)
 return articles,{'observed_skus':observed,'history_skus':len(history),'sources_ok':len(results),'sources_total':len(tasks),'errors':warnings,'source_results':[{'name':name,'kind':kind,'ok':(kind,name) in results,'items':len(results.get((kind,name),[]))} for kind,name,_ in tasks],'candidate_sources':sorted(set(a['source'] for a in articles))}
