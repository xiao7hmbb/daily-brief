"""Import ChatGPT's daily public-price research, never treat it as a live API."""
import json, math, datetime as dt, re
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from deal_categories import classify, CATEGORIES
from price_history import valid_gtin
from edition_features import is_grocery
ROOT=Path(__file__).resolve().parents[1]
INBOX=ROOT/'data/chatgpt_deals.json'
DOMAINS={
 'Amazon Canada':['amazon.ca'],'Costco Canada':['costco.ca'],
 'Canada Computers':['canadacomputers.com'],'Memory Express':['memoryexpress.com'],
 'Newegg Canada':['newegg.ca'],'Apple Canada':['apple.com'],
 'Walmart Canada':['walmart.ca'],'Staples Canada':['staples.ca'],
 'Canadian Tire':['canadiantire.ca'],'IKEA Canada':['ikea.com'],
 'The Home Depot Canada':['homedepot.ca'],'RONA':['rona.ca'],
 'London Drugs':['londondrugs.com'],'Visions Electronics':['visions.ca'],
 'Sport Chek':['sportchek.ca'],'Shoppers Drug Mart':['shoppersdrugmart.ca'],
 'Real Canadian Superstore':['realcanadiansuperstore.ca'],'No Frills':['nofrills.ca'],
 'Giant Tiger':['gianttiger.com'],'The Brick':['thebrick.com'],
 'Loblaws':['loblaws.ca'],'Food Basics':['foodbasics.ca'],'Metro':['metro.ca'],
 'FreshCo':['freshco.com'],'Sobeys':['sobeys.com'],'Fortinos':['fortinos.ca'],
 'Foodland':['foodland.ca'],'Farm Boy':['farmboy.ca'],'T&T Supermarket':['tntsupermarket.com'],'Longo’s':['longos.com']}
GROCERS={'No Frills','Loblaws','Real Canadian Superstore','Food Basics','Metro','FreshCo','Sobeys','Fortinos','Foodland','Farm Boy','T&T Supermarket','Longo’s','Walmart Canada','Costco Canada'}
def number(v):
 if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<=0:return None
 return round(v,2)
def stamp(v):
 try:
  t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
  return t.astimezone(dt.timezone.utc) if t.tzinfo else None
 except (ValueError,TypeError,AttributeError):return None
def domain_matches(url,retailer):
 if not isinstance(url,str):return False
 try:
  p=urlsplit(url);host=p.hostname or ''
  if p.scheme!='https' or p.username or p.password or p.port not in (None,443) or not p.path or p.path=='/':return False
  if retailer in ('Apple Canada','IKEA Canada') and not re.match(r'^/ca(?:/|$)|^/ca-en(?:/|$)',p.path,re.I):return False
  return any(host==d or host.endswith('.'+d) for d in DOMAINS.get(retailer,[]))
 except ValueError:return False
DISCOVERY_PLATFORMS={'Flipp':('flipp.com',),'Flyers Now':('flyers.now',),'Canadian Savers':('canadiansavers.ca',),'Bidou':('bidou.store',)}
def normalize(row,now,score,reason=None,observation_only=False):
 def fail(code):
  if reason is not None:reason.append(code)
  return None
 if not isinstance(row,dict):return fail('invalid row')
 if not isinstance(row.get('retailer'),str):return fail('unsupported retailer, URL or title')
 title=row.get('title');retailer=row.get('retailer');url=row.get('url')
 if not isinstance(title,str) or not 5<=len(title)<=350 or retailer not in DOMAINS or not domain_matches(url,retailer):return fail('unsupported retailer, URL or title')
 if row.get('currency')!='CAD' or row.get('availability') not in ('in_stock','unknown'):return fail('currency or availability')
 observed=stamp(row.get('observed_at'))
 if not observed or not -300<=(now-observed).total_seconds()<=26*3600:return fail('invalid or stale observation')
 # Prevent prior-day research from leaking into today's edition.
 if observed.astimezone(ZoneInfo('Asia/Taipei')).date()!=now.astimezone(ZoneInfo('Asia/Taipei')).date():return fail('wrong local date')
 source_type=row.get('source_type','product_page')
 if source_type not in ('product_page','official_promotion','grocery_listing'):return fail('unsupported source type')
 if source_type=='grocery_listing':
  if retailer not in GROCERS or not isinstance(row.get('price_unit'),str) or row['price_unit'] not in ('pack','each','kg','lb') or not row.get('location') or not row.get('offer_terms'):return fail('missing grocery unit or terms')
  size=row.get('package_size','')
  if observation_only and row['price_unit'] in ('kg','lb') and size in (None,''):
   size='Variable weight'
  if not isinstance(size,str) or not 1<=len(size.strip())<=80:return fail('missing grocery package')
  if observation_only and row['price_unit'] in ('pack','each') and re.search(r'\d\s*(?:[-–—]|to|or)\s*\d',size,re.I):
   return fail('ambiguous grocery package')
  # Only current official indexed listings with exact package/unit and
  # matching prices. No inferred SKU or expiry.
  if not row.get('evidence'):return fail('missing evidence')
 if source_type=='official_promotion' and (not isinstance(row.get('sku'),str) or not re.fullmatch(r'[A-Za-z0-9-]{3,40}',row['sku']) or not row.get('expires_at')):return fail('missing promotion SKU or expiry')
 if row.get('expires_at'):
  expiry=stamp(row['expires_at'])
  if not expiry or expiry<=now:return fail('expired or invalid expiry')
 price=number(row.get('price'));regular=number(row.get('regular_price'));saving=number(row.get('saving_cad'))
 if observation_only:
  if source_type!='grocery_listing' or not price or row.get('regular_price') is not None or row.get('saving_cad') is not None:return fail('invalid price-only grocery observation')
 else:
  if not all((price,regular,saving)) or regular<=price or abs(regular-price-saving)>.021:return fail('invalid price arithmetic')
  if round(saving*100)*100<=round(regular*100)*15:return fail('discount <=15%')
 evidence=row.get('evidence')
 if not isinstance(evidence,str) or not 10<=len(evidence)<=450:return fail('missing evidence')
 condition=row.get('condition')
 if condition not in ('new','refurbished','open_box','clearance','unknown'):return fail('invalid condition')
 # Forbid generic aggregate pages without product-level price evidence; the
 # task is responsible for verifying that the URL refers to the exact item.
 c=classify(title)
 if not c or (observation_only and c!='Groceries'):return fail('unsupported product category')
 if re.search(r'\b(sold out|expired|out of stock|gift card resale)\b',title,re.I):return fail('expired or unavailable title')
 stock='Source reports in stock' if row['availability']=='in_stock' else 'Stock unverified'
 price_basis='Public retailer page; ChatGPT search; source-reported reference price'
 if source_type=='official_promotion':price_basis='Official indexed promotion; source-reported reference price'
 if source_type=='grocery_listing':
  price_basis='Official grocery listing; observed price only' if observation_only else 'Official grocery listing; source-reported reference price'
 d=dict(price=price,regular_price=regular,saving_cad=round(regular-price,2) if regular else None,
        merchant_discount_pct=round((regular-price)/regular*100,2) if regular else None,
        currency='CAD',product_category=c,retailer=retailer,stock=stock,
        condition=condition,verified=False,kind='ChatGPT search',observed_at=observed.isoformat(),
        price_basis=price_basis,
        evidence=evidence,location=str(row.get('location') or '')[:120],
        sku=str(row.get('sku') or '')[:80] or None,gtin=valid_gtin(row.get('gtin')),
        source_type=source_type,offer_terms=str(row.get('offer_terms') or '')[:180],verification='Indexed official promotion; check current price' if source_type=='official_promotion' else 'Source-reported retailer price',
        seller=retailer if row.get('seller')==retailer else 'unknown',price_scope='unconditional' if row.get('unconditional') is True and not row.get('location') else 'unknown',
        relevance=95,value_score=min(95,45+(regular-price)/regular*100) if regular else 45)
 if source_type=='grocery_listing':
  d.update(price_unit=row['price_unit'],package_size=size.strip(),price_scope='unknown',verification='Indexed grocery price; local price and stock unverified')
 if row.get('expires_at'):d['expires_at']=row['expires_at']
 lead=row.get('discovery_url');platform=row.get('discovery_platform')
 if isinstance(lead,str):
  try:
   u=urlsplit(lead)
   if u.scheme=='https' and u.hostname in ('www.reddit.com','reddit.com','old.reddit.com') and not u.username and not u.password and u.port in (None,443) and re.match(r'^/r/(bapcsalescanada|ShopCanada)/comments/[a-z0-9]+(?:/|$)',u.path,re.I):
    d['discovery_source']='Reddit';d['discovery_url']=lead
   elif isinstance(platform,str) and platform in DISCOVERY_PLATFORMS and u.scheme=='https' and not u.username and not u.password and u.port in (None,443) and u.path not in ('','/') and any(u.hostname==host or (u.hostname or '').endswith('.'+host) for host in DISCOVERY_PLATFORMS[platform]):
    d['discovery_source']=platform;d['discovery_url']=lead
  except ValueError:pass
 return dict(category='消费折扣',title=title,source=retailer,url=url,published=observed.isoformat(),
             score=score('消费折扣',title,retailer,0,deal=d),aggregated=False,deal=d)
def listing_identity(article):
 d=article['deal']
 if d.get('source_type')=='official_promotion':
  return (article['source'],d['sku'],d['location'],d['offer_terms'])
 if d.get('source_type')=='grocery_listing':
  return (article['source'],article['title'].casefold(),d['package_size'],d['price_unit'],d['location'],d['offer_terms'])
 return (article['url'],)

def load(now,score,path=INBOX,price_only=None,*,include_groceries=True):
 try:raw=json.loads(path.read_text(encoding='utf-8'))
 except (OSError,ValueError):return [],{'status':'unavailable','accepted':0,'rejected':0}
 if not isinstance(raw,dict) or raw.get('version')!=1 or not isinstance(raw.get('offers'),list):return [],{'status':'invalid','accepted':0,'rejected':0}
 generated=stamp(raw.get('generated_at'))
 # Quarantine known unverified manual research batch without modifying inbox.
 if generated==stamp('2026-12-04T01:04:15.577Z'):
  return [],{'status':'quarantined','accepted':0,'rejected':len(raw['offers']),'reason':'Unverified manual batch 2026-12-04; excluded from publication and history'}
 if not generated or not -300<=(now-generated).total_seconds()<=26*3600 or generated.astimezone(ZoneInfo('Asia/Taipei')).date()!=now.astimezone(ZoneInfo('Asia/Taipei')).date():return [],{'status':'stale','accepted':0,'rejected':len(raw['offers'])}
 offers=[];seen=set();by_retailer={}
 for row in raw['offers'][:1000]:
  name=row.get('retailer') if isinstance(row,dict) and isinstance(row.get('retailer'),str) and row.get('retailer') in DOMAINS else 'Unknown retailer'
  r=by_retailer.setdefault(name,{'submitted':0,'accepted':0,'rejected':{}});r['submitted']+=1
  why=[];a=normalize(row,now,score,why)
  if not a:
   key=why[0] if why else 'invalid row';r['rejected'][key]=r['rejected'].get(key,0)+1;continue
  if not include_groceries and is_grocery(a['deal']):continue
  key=listing_identity(a)
  if key in seen:r['rejected']['duplicate listing']=r['rejected'].get('duplicate listing',0)+1;continue
  seen.add(key);offers.append(a);r['accepted']+=1
 observation_status={'submitted':0,'accepted':0,'rejected':{}}
 raw_observations=raw.get('price_observations',[])
 if include_groceries and isinstance(raw_observations,list):
  observation_status['submitted']=len(raw_observations)
  for row in raw_observations[:1000]:
   why=[];a=normalize(row,now,score,why,observation_only=True)
   if not a:
    k=why[0] if why else 'invalid row';observation_status['rejected'][k]=observation_status['rejected'].get(k,0)+1;continue
   key=listing_identity(a)
   if key in seen:observation_status['rejected']['duplicate listing']=observation_status['rejected'].get('duplicate listing',0)+1;continue
   seen.add(key);observation_status['accepted']+=1
   if price_only is not None:price_only.append(a)
  if len(raw_observations)>1000:observation_status['rejected']['input limit']=len(raw_observations)-1000
 research={}
 for name,row in (raw.get('research') or {}).items() if isinstance(raw.get('research'),dict) else []:
  if name not in DOMAINS and name!='Reddit':continue
  if not isinstance(row,dict):continue
  seen_count=row.get('examined');reasons=row.get('rejected')
  if isinstance(seen_count,int) and not isinstance(seen_count,bool) and 0<=seen_count<=10000 and isinstance(reasons,dict):
   allowed={'missing price pair','stale or expired','access restricted','stock or seller unclear','discount <=15%','duplicate','other'}
   clean={k:v for k,v in reasons.items() if k in allowed and isinstance(v,int) and not isinstance(v,bool) and 0<=v<=10000}
   research[name]={'examined':seen_count,'rejected':clean}
 platform_stats={}
 platforms=raw.get('research_platforms')
 if isinstance(platforms,dict):
  for name,row in platforms.items():
   if name not in DISCOVERY_PLATFORMS or not isinstance(row,dict):continue
   n=row.get('examined');state=row.get('status')
   if type(n) is int and 0<=n<=10000 and state in ('searched','restricted','no current results','unavailable'):
    platform_stats[name]={'examined':n,'status':state}
 return offers,{'research_platforms':platform_stats,'price_observations':observation_status,'by_retailer':by_retailer,'research':research,'research_status':'reported' if research else 'not reported','status':'loaded','accepted':len(offers),'rejected':len(raw['offers'])-len(offers),'input_limit_skipped':max(0,len(raw['offers'])-1000),'generated_at':generated.isoformat(),'retailers':sorted(set(a['source'] for a in offers))}
