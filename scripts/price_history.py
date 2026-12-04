"""Daily observation ledger for all sources; never merge ambiguous variants."""
import datetime as dt, hashlib, json, math, re
from pathlib import Path
from statistics import mean
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[1]
META=ROOT/'data/deal_price_meta.json'
DAILY=ROOT/'data/price_observations'
TZ=ZoneInfo('Asia/Taipei')
def read(path,default):
 try:return json.loads(path.read_text(encoding='utf-8'))
 except FileNotFoundError:return default
def write(path,value):
 path.parent.mkdir(parents=True,exist_ok=True)
 tmp=path.with_suffix('.tmp')
 tmp.write_text(json.dumps(value,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 tmp.replace(path)
def canonical(url):
 p=urlsplit(url)
 # Preserve variant selection, remove only known tracking parameters.
 q=[(k,v) for k,v in parse_qsl(p.query,keep_blank_values=True) if not (k.lower().startswith('utm_') or k.lower() in ('trk','ref','tag','fbclid','gclid'))]
 return urlunsplit((p.scheme.lower(),p.netloc.lower(),p.path.rstrip('/'),urlencode(sorted(q)),''))
def valid_gtin(v):
 if not isinstance(v,str) or not re.fullmatch(r'\d{8}|\d{12}|\d{13}|\d{14}',v):return None
 if sum(int(n)*(3 if i%2 else 1) for i,n in enumerate(reversed(v)))%10:return None
 return v.zfill(14)
def normalize_title(s):
 return ' '.join(re.findall(r'[a-z0-9]+',str(s).lower()))
def listing_key(a):
 d=a.get('deal',{});source=a['source']
 if source=='Best Buy Canada' and d.get('sku'):
  return 'bestbuy-ca:'+str(d['sku'])+':'+d.get('condition','as listed')
 # Community threads aren't persistent merchant listings: never combine
 # across threads, stores, configurations, conditions or price terms.
 identity=[source,('sku:'+str(d['sku'])) if d.get('source_type')=='official_promotion' and d.get('sku') else canonical(a['url']),normalize_title(a['title']),d.get('condition','unknown'),d.get('seller','unknown'),d.get('location',''),d.get('price_scope','unknown')]
 if d.get('source_type')=='official_promotion':identity.append(d.get('offer_terms',''))
 if d.get('source_type')=='grocery_listing':
  identity[1]='grocery-listing';identity.extend([d.get('package_size'),d.get('price_unit'),d.get('offer_terms','')])
  if source=='Bidou':
   identity.append(d.get('retailer','Unknown retailer'))
   if d.get('price_unit')=='listed' or 'not independently comparable' in str(d.get('offer_terms','')):
    identity.extend([canonical(a['url']),str(d.get('observed_at') or a['published'])[:10]])
 if source=='RedFlagDeals':
  m=re.search(r'(?:[?&]t=)(\d+)',a['url'])
  if m:identity[1]='redflagdeals-thread:'+m.group(1)
 # Strip changing price amounts from the title only for community threads.
 if source=='RedFlagDeals':
  identity[2]=normalize_title(re.sub(r'(?:C|CA|CAD)?\$\s*\d[\d,.]*','',a['title'],flags=re.I))
 return 'listing:'+hashlib.sha256(json.dumps(identity,ensure_ascii=False).encode()).hexdigest()[:32]
def stats(points,day,price):
 valid={d:v for d,v in points.items() if d<=day and isinstance(v,(int,float)) and math.isfinite(v) and v>0}
 prior={d:v for d,v in valid.items() if d<day}
 result={'observations':len(valid),'prior_observations':len(prior),'history_points':[[d,v] for d,v in sorted(valid.items())[-365:]]}
 if prior:
  result.update(observed_low=min(valid.values()),observed_high=max(valid.values()),new_observed_low=price<min(prior.values()))
 else:result['history_status']='First observation'
 for n in (30,90,365):
  start=(dt.date.fromisoformat(day)-dt.timedelta(days=n)).isoformat()
  rows=[v for d,v in prior.items() if d>=start]
  result[f'samples_{n}d']=len(rows)
  if len(rows)>=5:
   avg=mean(rows);result[f'avg_{n}d']=round(avg,2);result[f'vs_{n}d_avg_pct']=round((price/avg-1)*100,2)
 return result
def snapshot(a,key,day):
 d=a['deal']
 return {'key':key,'title':a['title'],'source':a['source'],'retailer':d.get('retailer') or a['source'],'url':a['url'],'sku':d.get('sku'),'gtin':valid_gtin(d.get('gtin')),'condition':d.get('condition','unknown'),'seller':d.get('seller','unknown'),'location':d.get('location',''),'price_scope':d.get('price_scope','unknown'),'currency':'CAD','price':d['price'],'regular_price':d.get('regular_price'),'saving_cad':d.get('saving_cad'),'stock':d.get('stock','unknown'),'kind':d.get('kind','unknown'),'verified':bool(d.get('verified')),'price_basis':d.get('price_basis'),'observed_at':d.get('observed_at') or a['published'],'date':day,'evidence':d.get('evidence'),'source_type':d.get('source_type'),'offer_terms':d.get('offer_terms'),'verification':d.get('verification'),'price_unit':d.get('price_unit'),'package_size':d.get('package_size')}
def eligible_observation(a):
 d=a.get('deal',{})
 if d.get('kind')=='Deal lead':return False
 if d.get('discovery_source') in ('Lowvyn','Reddit','Public index') and d.get('kind')!='Retailer product page' and not (d.get('kind')=='ChatGPT search' and d.get('source_type') in ('product_page','official_promotion','grocery_listing') and d.get('evidence')):return False
 return not isinstance(d.get('price'),bool)
def collect(history,observations,now):
 observations=[a for a in observations if eligible_observation(a)]
 day=now.astimezone(TZ).date().isoformat()
 meta=read(META,{})
 ledger=read(DAILY/(day+'.json'),{})
 # Repair the previous version's accidental extra empty term in legacy
 # listing hashes, without touching unrelated listings or losing dated prices.
 # Only merge when recomputed identity exactly matches an existing legacy key.
 for old,row in list(meta.items()):
  if not old.startswith('listing:') or row.get('source_type')=='official_promotion' or old not in history:continue
  if not row.get('source') or not row.get('url') or not row.get('title'):continue
  a=dict(source=row['source'],url=row['url'],title=row['title'],deal=row)
  new=listing_key(a)
  if old==new or new not in history:continue
  old_time=row.get('observed_at','');new_time=meta.get(new,{}).get('observed_at','')
  for date,price in history[old].items():
   if date not in history[new] or old_time>=new_time:history[new][date]=price
  history.pop(old)
  if old_time>=new_time:meta[new]=dict(row,key=new)
  meta.pop(old)
  if old in ledger:
   item=ledger.pop(old)
   if item.get('observed_at','')>=ledger.get(new,{}).get('observed_at',''):ledger[new]=dict(item,key=new)
 today={}
 # Pick latest same-day observation; do not count multiple runs as days.
 for a in observations:
  d=a.get('deal',{})
  p=d.get('price')
  if not isinstance(p,(int,float)) or not math.isfinite(p) or p<=0:continue
  key=listing_key(a);row=snapshot(a,key,day)
  previous=today.get(key)
  if previous and (bool(previous.get('verified')),previous['observed_at'])>(bool(row.get('verified')),row['observed_at']):continue
  today[key]=row
 for key,row in today.items():
  old=ledger.get(key)
  if old and (bool(old.get('verified')),old.get('observed_at',''))>(bool(row.get('verified')),row['observed_at']):continue
  history.setdefault(key,{})[day]=row['price']
  ledger[key]=row
  meta[key]={k:v for k,v in row.items() if k not in ('price','regular_price','saving_cad','evidence')}
 # Compare exact GTIN only; condition, seller, scope and current availability
 # must be explicit. Never compare a community lead or unknown condition.
 groups={}
 for key,row in today.items():
  if row['gtin'] and row['condition']=='new' and row['seller']==row['retailer'] and row['price_scope']=='unconditional' and row['stock'] in ('在线有货','In stock online','Source reports in stock'):
   groups.setdefault(row['gtin'],[]).append(row)
 for a in observations:
  d=a.get('deal',{});key=listing_key(a)
  if key not in today:continue
  if key not in history:continue
  d['history_key']=key;d.update(stats(history[key],day,d['price']))
  row=today[key]
  if row not in groups.get(row['gtin'],[]):continue
  other=[x for x in groups[row['gtin']] if x['retailer']!=row['retailer']]
  if other:
   best=min(other,key=lambda x:x['price'])
   d['same_item_comparison']={'retailer':best['retailer'],'price':best['price'],'url':best['url'],'gtin':row['gtin'],'difference':round(d['price']-best['price'],2)}
   cheapest={}
   for x in other:
    if x['retailer'] not in cheapest or x['price']<cheapest[x['retailer']]['price']:cheapest[x['retailer']]=x
   d['same_item_quotes']=[{k:x[k] for k in ('retailer','price','url','gtin','date','stock')} for x in sorted(cheapest.values(),key=lambda x:x['price'])]
 write(META,meta);write(DAILY/(day+'.json'),ledger)
 counts={}
 for row in today.values():counts[row['source']]=counts.get(row['source'],0)+1
 return {'observed_listings':len(today),'tracked_listings':len(history),'price_points':sum(len(v) for v in history.values()),'days':len({d for v in history.values() for d in v}),'by_source':counts,'ledger_date':day,'same_item_comparisons':sum(bool(a.get('deal',{}).get('same_item_comparison')) for a in observations)}
