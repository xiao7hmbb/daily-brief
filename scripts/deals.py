"""Independent deal discovery and first-party product price tracking.

Public community feeds are display-only references and discovery leads. Product histories use same retailer
SKU, currency and condition; no cross-SKU or claimed list-price comparisons.
"""
import re, json, datetime as dt, math, time, urllib.error, urllib.parse, xml.etree.ElementTree as ET, concurrent.futures
from pathlib import Path
from statistics import mean
from html.parser import HTMLParser
import html
import urllib.robotparser
import urllib.request
from deal_categories import classify as deal_classify
import supplemental_deals
import deal_diagnostics
import deal_discovery
import collection_runtime
import grocery_feeds
import price_history
import edition_features
ROOT=Path(__file__).resolve().parents[1]
HISTORY=ROOT/'data/deal_prices.json'
FEEDS=[('RedFlagDeals','https://forums.redflagdeals.com/feed/forum/9'),('MobileSyrup','https://mobilesyrup.com/feed/'),('iPhone in Canada','https://www.iphoneincanada.ca/feed/')]
DISCOVERY=[('DealCanuck','https://dealcanuck.ca/')]
SEARCHES={
 'Canadian tech deals':'(site:mobilesyrup.com OR site:iphoneincanada.ca OR site:dealcanuck.ca OR site:dealfeed.ca) (deal OR discount OR sale OR refurbished) (Canada OR Canadian OR Costco OR Amazon.ca OR Best Buy)',
 'Canadian PC deals':'(site:mobilesyrup.com OR site:iphoneincanada.ca OR site:forums.redflagdeals.com) (laptop OR iPad OR desktop OR mini PC OR graphics card OR SSD) (deal OR sale OR discount OR price)',
 'Canadian retailer deals':'(site:canadacomputers.com OR site:memoryexpress.com OR site:newegg.ca OR site:costco.ca OR site:apple.com/ca) (deal OR sale OR discount OR clearance OR refurbished)',
 'Amazon Canada deals':'(site:amazon.ca OR site:forums.redflagdeals.com OR site:mobilesyrup.com) (Amazon.ca OR Amazon Canada) (deal OR savings OR sale OR coupon)',
 'Staples Canada deals':'(site:staples.ca OR site:forums.redflagdeals.com OR site:dealcanuck.ca) (Staples Canada OR Staples) (deal OR clearance OR sale)',
 'Newegg Canada deals':'(site:newegg.ca OR site:forums.redflagdeals.com) (Newegg Canada OR Newegg.ca) (deal OR sale OR promo)',
 'Memory Express deals':'(site:memoryexpress.com OR site:forums.redflagdeals.com) (Memory Express) (sale OR clearance OR bundle OR deal)',
 'Canada Computers deals':'(site:canadacomputers.com OR site:forums.redflagdeals.com) (Canada Computers) (sale OR clearance OR bundle OR deal)',
 'No Frills grocery deals':'(site:nofrills.ca OR site:forums.redflagdeals.com) "No Frills" (flyer OR deals OR sale)',
 'Loblaws grocery deals':'(site:loblaws.ca OR site:forums.redflagdeals.com) Loblaws (flyer OR deals OR sale)',
 'Superstore grocery deals':'(site:realcanadiansuperstore.ca OR site:forums.redflagdeals.com) "Real Canadian Superstore" (flyer OR deals OR sale)',
 'Food Basics grocery deals':'(site:foodbasics.ca OR site:forums.redflagdeals.com) "Food Basics" (flyer OR sale OR deals)',
 'Metro grocery deals':'(site:metro.ca OR site:forums.redflagdeals.com) Metro Ontario (flyer OR grocery sale)',
 'Other Ontario grocery deals':'(site:freshco.com OR site:sobeys.com OR site:fortinos.ca OR site:foodland.ca OR site:tntsupermarket.com OR site:foodmart.ca OR site:walmart.ca) (flyer OR grocery sale OR savings) Ontario'}
# Independent indexed search per supported merchant (not an official price API).
MERCHANT_QUERIES={}
for _merchant,_domains in supplemental_deals.DOMAINS.items():
 _name=_merchant+' official index'
 SEARCHES[_name]='('+' OR '.join('site:'+d for d in _domains)+') (sale OR deals OR flyer OR savings OR clearance) Canada'
 MERCHANT_QUERIES[_merchant]=_name
SEARCHES['Reddit PC discovery']='site:reddit.com/r/bapcsalescanada (deal OR sale OR price)'
SEARCHES['Reddit shopping discovery']='site:reddit.com/r/ShopCanada (deal OR sale OR price)'
SEARCHES['Lowvyn index discovery']='site:lowvyn.com (deal OR sale OR discount) Canada'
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
 return bool(deal_classify(title) and (source in ('RedFlagDeals','r/bapcsalescanada','DealCanuck') or re.search(PROMO,title,re.I)))

WATCH=[
 'gaming laptop','laptop','desktop gaming computer','mini PC',
 'iPad','tablet','unlocked smartphone','Apple Pencil',
 'graphics card','SSD','motherboard','computer memory','CPU',
 'monitor','keyboard mouse','printer','laptop accessories',
 'headphones','wireless earbuds','bluetooth speaker','soundbar',
 'smart TV','projector','gaming console','game controller','Nintendo Switch',
 'digital camera','action camera','drone','dash cam',
 'mesh wifi router','smart home security','smart doorbell',
 'air fryer','espresso machine','food processor','vacuum','air purifier',
 'refrigerator','washer dryer','small kitchen appliances',
 'smartwatch','electric toothbrush','electric shaver','hair dryer',
 'office chair','standing desk','home tools','cookware'
]
TECH=r'\b(ipad|apple pencil|macbook|laptop|notebook|desktop|gaming pc|mini pc|computer|graphics card|gpu|rtx|radeon|ssd|nvme|ddr[45]|ram|monitor|processor|cpu|costco|air fryer|vacuum|appliance|apple tv|airpods|iphone|tablet|smartphone|phone plan|internet plan|headphones|earbuds|television|tv|router|keyboard|mouse|printer|power bank|grocer\w*|household|washer|dryer)\b'
BLOCK=r'\b(expired|oos|out of stock|sold out|megathread|discussion|wanted|coupon request|gift card resale)\b'
def num(value):
 try:
  x=float(value)
  return round(x,2) if math.isfinite(x) and x>0 else None
 except (ValueError,TypeError):return None

# Only accept amounts with a clear relationship; never guess a reference price.
MONEY=r'(?:(?:CAD|CA|C)\s*\$|\$)\s*(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)(?![\d.,])'
def reported_prices(title,description='',source=''):
 # Reject unclear ranges, monthly plans, US currency and conditional offers.
 text=html.unescape(title+' | '+description)
 if re.search(r'\b(?:up to|as low as|starting (?:at|from)|per month|monthly|after trade.in|with trade.in|USD|US\$|USD\$)\b|US\$',text,re.I):return None
 # A crossed-out price in RSS is an explicit reference, not another current price.
 text=re.sub(r'<(?:del|s|strike)\b[^>]*>(.*?)</(?:del|s|strike)>',r' was \1 ',text,flags=re.I|re.S)
 text=re.sub(r'<[^>]+>',' ',text)
 text=re.sub(r'\s+',' ',text).strip()
 if source not in ('DealCanuck','RedFlagDeals','r/bapcsalescanada','MobileSyrup','iPhone in Canada','Best Buy Canada') and not re.search(r'\bCAD\b|C\$',text,re.I):return None
 def money(x):return num(x.replace(',',''))
 explicit_current=re.search(r'\b(?:sale price|deal price|current price|now|price)\s*[:=-]?\s*'+MONEY,text,re.I)
 old_match=re.search(r'\b(?:was|original price|list price|regular price|reference price|reg\.?)\s*[:=-]?\s*'+MONEY,text,re.I)
 save_match=re.search(r'\b(?:save|saving|savings|you save)\s*[:=-]?\s*'+MONEY,text,re.I)
 amount_off=re.search(MONEY+r'\s*off\b',text,re.I)
 # Look for an adjacent price pair, not two unrelated numbers in an article.
 pair=re.search(MONEY+r'\s*(?:[|,;–—(-]\s*)*(?:was|original(?:ly| price)?|regular(?: price)?|reg\.?|list price)\s*[:=-]?\s*'+MONEY,text,re.I)
 if not pair:
  pair=re.search(MONEY+r'\s*~{2}\s*'+MONEY+r'\s*~{2}',text,re.I)
 saving=money(save_match.group(1)) if save_match else money(amount_off.group(1)) if amount_off else None
 price=money(explicit_current.group(1)) if explicit_current else money(pair.group(1)) if pair else None
 regular=money(old_match.group(1)) if old_match else money(pair.group(2)) if pair else None
 if price is None and saving is not None:
  match=re.search(MONEY+r'\s*(?:[|,;–—(-]\s*)*(?:save|saving|savings|you save)\s*[:=-]?\s*'+MONEY,text,re.I)
  if match:price=money(match.group(1))
 # DealCanuck RSS can report three amounts with labels or no punctuation.
 if price is None and source=='DealCanuck' and saving is not None:
  amounts=re.findall(MONEY,text,re.I)
  if len(amounts)==3:
   p,r,s=[money(a) for a in amounts]
   if p and r and s and abs(r-p-s)<0.02 and abs(s-saving)<0.02:price,regular=p,r
 if price is None:return None
 if regular is not None:
  delta=round(regular-price,2)
  if delta<=0 or (saving is not None and abs(delta-saving)>0.02):return None
  saving=delta
 elif saving is not None:regular=round(price+saving,2)
 else:return None
 if saving<=0 or regular<=price:return None
 return {'price':price,'regular_price':regular,'saving_cad':saving,'currency':'CAD','merchant_discount_pct':round(saving/regular*100,2),'price_basis':'Source-reported price and reference price'}

def reference_offer(a,now,score):
 """A recent source-reported CAD pair, never a merchant observation."""
 title=a.get('title','');source=a.get('source','');url=a.get('url','')
 if not lead_eligible(title,source):return None
 p=urllib.parse.urlsplit(url)
 if p.scheme not in ('http','https') or not p.hostname or p.username or p.password:return None
 # Lowvyn is discovery-only pending authorization, never republish its quotes.
 if 'lowvyn' in source.casefold() or p.hostname=='lowvyn.com' or p.hostname.endswith('.lowvyn.com'):return None
 published=price_history.observation_time(a.get('published'))
 if not published or not -7200<=(now-published).total_seconds()<=48*3600:return None
 description=a.get('_deal_description',a.get('summary',''))
 # Do not publish explicitly ended, conditional or ambiguous offers.
 if re.search(BLOCK,title+' '+description,re.I):return None
 if re.search(r'\b(?:after coupon|after rebate|mail.in rebate|with trade.in|after trade.in|membership required|subscription required|multi.buy|up to|starting at|as low as)\b',title+' '+description,re.I):return None
 if re.search(r'\b(?:ended|ends? november 30|ends? nov\.? 30)\b',title,re.I) and now.month==12:return None
 amounts=reported_prices(title,description,source)
 if not amounts:return None
 if round(amounts['saving_cad']*100)*100<=round(amounts['regular_price']*100)*15:return None
 category=deal_classify(title)
 if not category:return None
 d=dict(amounts,kind='Deal lead',reference_only=True,verified=False,stock='Price and stock unverified',
        observed_at=published.isoformat(),product_category=category,relevance=90,
        value_score=min(65,35+amounts['merchant_discount_pct']/2),
        verification='Unverified · Reference only; not included in price history or price alerts',
        price_basis='Source-reported price and reference price; not independently verified')
 merchant=deal_diagnostics.merchant(a)
 if merchant!='Unknown retailer':d['retailer']=merchant
 # A named Best Buy reference must still count toward the section-local cap.
 if re.search(r'\bbest\s*buy\b',title,re.I):d['retailer']='Best Buy Canada'
 return dict(a,deal=d,score=score('消费折扣',title,source,(now-published).total_seconds()/3600,a.get('aggregated',False),deal=d))

def load_history():
 try:return json.loads(HISTORY.read_text(encoding='utf-8'))
 except FileNotFoundError:return {}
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
 url='https://www.bestbuy.ca/api/v2/json/search?'+urllib.parse.urlencode({'query':query,'lang':'en-CA','page':1,'pageSize':24,'currentRegion':'ON'})
 return parse_products(get(url))
def normalize_product(p):
 sku=str(p.get('sku') or p.get('productId') or '')
 title=p.get('name') or p.get('title')
 if not re.fullmatch(r'\d{8}',sku) or not isinstance(title,str) or not deal_classify(title):return None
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
 relative=p.get('productUrl') or ''
 url=urllib.parse.urljoin('https://www.bestbuy.ca',relative) if isinstance(relative,str) and relative.startswith('/en-ca/product/') else 'https://www.bestbuy.ca/en-ca/product/'+sku
 return {'sku':sku,'title':title,'price':price,'regular':regular,'condition':condition,'stock':stock,'url':url,'gtin':price_history.valid_gtin(str(p.get('upc') or p.get('gtin') or ''))}

class DealPage(HTMLParser):
 """Extract only explicit price information, without scripts or page navigation."""
 def __init__(self):
  super().__init__(convert_charrefs=True);self.skip=0;self.parts=[];self.in_title=False;self.titles=[]
 def handle_starttag(self,tag,attrs):
  if tag in ('script','style','noscript','svg','nav','footer'):self.skip+=1
  if tag=='h1':self.in_title=True
  if tag in ('del','s','strike') and not self.skip:self.parts.append(' was ')
 def handle_endtag(self,tag):
  if tag in ('script','style','noscript','svg','nav','footer') and self.skip:self.skip-=1
  if tag=='h1':self.in_title=False
 def handle_data(self,data):
  if self.skip:return
  if self.in_title:self.titles.append(data)
  self.parts.append(data)
def page_amounts(raw,title):
 p=DealPage();p.feed(raw.decode('utf-8',errors='replace'))
 h=' '.join(p.titles)
 # A page must identify the specific product, not a generic search result.
 tokens=set(re.findall(r'[a-z0-9]{3,}',title.lower()))
 matched=tokens & set(re.findall(r'[a-z0-9]{3,}',h.lower()))
 if len(matched)<min(4,len(tokens)) or not h:return None
 text=' '.join(' '.join(p.parts).split())
 # A deal page's own "You save" label, not unrelated recommended offers.
 # Require a unique, arithmetic-consistent sequence immediately before it.
 m=re.search(MONEY+r'\s*(?:was\s*)?'+MONEY+r'\s*(?:You save|Save)\s*'+MONEY,text,re.I)
 if not m:
  m=re.search(MONEY+r'\s*[^$]{0,24}'+MONEY+r'\s*[^$]{0,24}(?:You save|Save)\s*'+MONEY,text,re.I)
 if not m:return None
 price,regular,saving=[num(v.replace(',','')) for v in m.groups()]
 if not all((price,regular,saving)) or abs(regular-price-saving)>.02 or regular<=price:return None
 # An expired label that indicates actual state rather than a button.
 if re.search(r'\b(?:this deal (?:has )?expired|deal is expired|no longer available)\b',text,re.I):return None
 return {'price':price,'regular_price':regular,'saving_cad':saving,'currency':'CAD','merchant_discount_pct':round(saving/regular*100,2),'price_basis':'Source-reported deal-page amounts'}
def dealcanuck_page_prices(get,candidates):
 # Respect robots rules and do not bypass restrictions. Only the existing
 # feed's individual DealCanuck links are eligible, never arbitrary URLs.
 try:
  robots=urllib.robotparser.RobotFileParser()
  robots.parse(get('https://dealcanuck.ca/robots.txt').decode('utf-8',errors='replace').splitlines())
 except Exception:return {}
 def fetch(a):
  url=a['url'];p=urllib.parse.urlparse(url)
  if p.scheme!='https' or p.hostname!='dealcanuck.ca' or not re.fullmatch(r'/deals/\d+/?',p.path) or not robots.can_fetch('DailyBrief',url):return (url,None)
  try:return (url,page_amounts(get(url),a['title']))
  except Exception:return (url,None)
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
  return dict(pool.map(fetch,candidates[:50]))

def deal_searches():
 if edition_features.GROCERIES_ENABLED:
  return SEARCHES
 grocery_only=supplemental_deals.GROCERS-{'Walmart Canada','Costco Canada'}
 excluded={MERCHANT_QUERIES[name] for name in grocery_only}
 return {name:query for name,query in SEARCHES.items() if name not in excluded and 'grocery deals' not in name}


def collect(get,now,parse_feed,score):
 history=load_history();query_audit={};day=now.astimezone(price_history.TZ).date().isoformat();articles=[];observations=[];warnings=[];results={}
 def job(task):
  kind,name,url=task
  if kind=='grocery_rss':return grocery_feeds.parse(get(url),now,score)
  if kind=='discover':url=discover_feed(get,url)
  if kind=='search':
   try:raw=get(url)
   except urllib.error.HTTPError as ex:
    if ex.code!=429:raise
    retry=ex.headers.get('Retry-After','5') if ex.headers else '5'
    try:delay=max(2,int(retry))
    except ValueError:raise ex
    if delay>15:raise ex
    time.sleep(delay);raw=get(url)
   return parse_feed(raw,'消费折扣','Google News',True,now)
  if kind in ('feed','discover'):return parse_feed(get(url),'消费折扣',name,False,now)
  return products(get,name)
 tasks=([('grocery_rss','Bidou Ontario RSS',grocery_feeds.URL)] if edition_features.GROCERIES_ENABLED else [])+[('feed',name,url) for name,url in FEEDS]+[('discover',name,url) for name,url in DISCOVERY]+[('search',name,search_url(q)) for name,q in deal_searches().items()]+[('product',q,'') for q in WATCH]
 results,task_status=collection_runtime.collect_tasks(tasks,job)
 for (kind,name),row in task_status.items():
  if row['status']=='failed':warnings.append(name+': '+row['error'])
 # Community/news/index quotes may be displayed as labelled references, never in the ledger.
 public_leads=[]
 for (kind,name),entries in results.items():
  if kind=='grocery_rss':
   articles.extend(entries['offers']);observations.extend(entries['observations'])
   query_audit[name]={'price_candidates':len(entries['offers']),'price_only_records':len(entries['observations']),'rejected':entries['rejected'],'feed_fields':entries['fields']}
   continue
  if kind=='product':continue
  audit=query_audit.setdefault(name,{'price_candidates':0,'rejected':{},'direct_links':0})
  for a in entries:
   if not edition_features.GROCERIES_ENABLED and (deal_classify(a['title'])=='Groceries' or deal_discovery.grocery_link(a['url'])):continue
   if not lead_eligible(a['title'],a['source']):deal_diagnostics.reject(audit,'ineligible title or category');continue
   if deal_discovery.merchant(a['url']):
    public_leads.append((a['url'],None));audit['direct_links']+=1
   if name=='Lowvyn index discovery':
    deal_diagnostics.reject(audit,'discovery only; publication not authorized');continue
   reference=reference_offer(a,now,score)
   if reference:
    reference['_deal_channel']=name;articles.append(reference)
    deal_diagnostics.bump(audit,'price_candidates');deal_diagnostics.bump(audit,'reference_candidates')
   else:deal_diagnostics.reject(audit,'no eligible recent source-reported CAD price pair')
 seen=set();observed=0
 for q in WATCH:
  for raw in results.get(('product',q),[]):
   p=normalize_product(raw)
   audit=query_audit.setdefault(q,{'price_candidates':0,'rejected':{}})
   if not p:deal_diagnostics.reject(audit,'invalid product data');continue
   if p['sku'] in seen:deal_diagnostics.reject(audit,'duplicate SKU');continue
   seen.add(p['sku'])
   if p['stock']=='无货':deal_diagnostics.reject(audit,'out of stock');continue
   observed+=1
   stats=record(history,'bestbuy-ca:'+p['sku']+':'+p['condition'],p['price'],day)
   observations.append(dict(category='消费折扣',title=p['title'],source='Best Buy Canada',url=p['url'],published=now.isoformat(),deal=dict(price=p['price'],regular_price=p['regular'],saving_cad=round(p['regular']-p['price'],2) if p['regular'] and p['regular']>p['price'] else None,condition=p['condition'],sku=p['sku'],gtin=p.get('gtin'),seller='Best Buy Canada',price_scope='unknown',stock=p['stock'],verified=True,kind='Retailer API',observed_at=now.isoformat(),price_basis='Retailer API')))
   discount=round((1-p['price']/p['regular'])*100,2) if p['regular'] and p['regular']>p['price'] else 0
   if not p['regular'] or p['regular']<=p['price'] or (discount<10 and not stats.get('new_observed_low')):deal_diagnostics.reject(audit,'no qualifying reference price or below preliminary threshold');continue
   value=max(45,min(92,40+discount)) if stats.get('prior_observations',0)<5 else min(100,max(45,50-stats.get('vs_30d_avg_pct',0)*1.5))
   if stats.get('new_observed_low'):value=max(value,75)
   deal=dict(stats,verified=True,price=p['price'],regular_price=p['regular'],saving_cad=round(p['regular']-p['price'],2),price_basis='Retailer-reported reference price',product_category=deal_classify(p['title']),merchant_discount_pct=discount,stock=p['stock'],condition=p['condition'],sku=p['sku'],gtin=p.get('gtin'),seller='Best Buy Canada',price_scope='unknown',currency='CAD',kind='商家报价',observed_at=now.isoformat(),relevance=100,value_score=value)
   # The listing price is confirmed from the retailer feed, availability may be unknown.
   if p['stock']!='在线有货':deal['value_score']=min(deal['value_score'],64)
   deal_diagnostics.bump(audit,'price_candidates')
   articles.append(dict(_deal_channel='Best Buy API',category='消费折扣',title=p['title'],source='Best Buy Canada',url=p['url'],published=now.isoformat(),score=score('消费折扣',p['title'],'Best Buy Canada',0,deal=deal),aggregated=False,deal=deal))
 discovered,discovery_status=deal_discovery.collect(now,score,public_leads=public_leads)
 articles.extend(discovered)
 for name,row in discovery_status.items():
  if row['status']=='failed':warnings.append(name+' discovery: '+row.get('error','unknown error'))
 extra,external_status=supplemental_deals.load(now,score,price_only=observations,include_groceries=edition_features.GROCERIES_ENABLED)
 for a in extra:a['_deal_channel']='ChatGPT Search'
 articles.extend(extra)
 if not edition_features.GROCERIES_ENABLED:
  articles=[a for a in articles if not edition_features.is_grocery(a['deal'])]
  observations=[a for a in observations if not edition_features.is_grocery(a['deal'])]
 # Explicitly exclude reference cards before the independent ledger guard.
 ledger_status=price_history.collect(history,observations+[a for a in articles if not a.get('deal',{}).get('reference_only')],now)
 save_history(history)
 print(f'Deals with price and savings: {len(articles)} candidates; {observed} distinct retailer SKUs recorded; {len(warnings)} source errors',flush=True)
 return articles,{'observed_skus':observed,'history_skus':len(history),'sources_ok':len(results),'sources_total':len(tasks),'errors':warnings,'source_results':[{'name':name,'kind':kind,'ok':(kind,name) in results,**task_status[(kind,name)],'items':results.get((kind,name),{}).get('items',0) if kind=='grocery_rss' else len(results.get((kind,name),[])),**query_audit.get(name,{'price_candidates':0,'rejected':{}})} for kind,name,_ in tasks],'candidate_sources':sorted(set(a['source'] for a in articles)),'chatgpt':external_status,'discovery':discovery_status,'merchant_queries':{name:query for name,query in MERCHANT_QUERIES.items() if query in deal_searches()},'price_database':ledger_status}
