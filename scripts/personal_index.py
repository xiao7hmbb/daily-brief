"""Public read-only auxiliary index for the personal dashboard.

The private watchlist is stored exclusively in the visitor's browser.
"""
import datetime as dt,json,math
from pathlib import Path
import edition_features
ROOT=Path(__file__).resolve().parents[1]
def read(path,default):
 try:return json.loads(path.read_text(encoding='utf-8'))
 except (OSError,ValueError):return default
def write(path,obj):
 path.write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
def positive(x):return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) and x>0
def build(data,root=ROOT):
 site=root/'site';archives=site/'archive';day=str(data.get('updated_at',''))[:10]
 history=read(root/'data/deal_prices.json',{})
 meta=read(root/'data/deal_price_meta.json',{})
 items={};hidden_grocery_keys=[]
 for k,points in history.items():
  if not isinstance(points,dict):continue
  valid=sorted((d,v) for d,v in points.items() if isinstance(d,str) and len(d)==10 and positive(v))
  if not valid:continue
  row=meta.get(k,{})
  if not isinstance(row,dict):row={}
  if k.startswith('reference:') or row.get('reference_only') or row.get('kind')=='Deal lead':continue
  if not edition_features.GROCERIES_ENABLED and edition_features.is_grocery(row):
   hidden_grocery_keys.append(k)
   continue
  items[k]={**{x:row.get(x) for x in ('title','retailer','source','url','condition','price_unit','package_size','location','offer_terms','observed_at','stock','gtin','seller','price_scope','source_type','product_category','expires_at')},'date':valid[-1][0],'price':valid[-1][1],'points':valid[-365:]}
 observed=data.get('deal_status',{}).get('price_database',{}).get('ledger_date')
 # Published cross-store eligibility matches price_history.collect. The ledger
 # index excludes ambiguous variants, conditional prices, and unknown stock.
 groups={}
 for k,row in items.items():
  if row['date']==observed and row.get('gtin') and row.get('condition')=='new' and row.get('seller')==row.get('retailer') and row.get('price_scope')=='unconditional' and row.get('stock') in ('在线有货','In stock online','Source reports in stock'):
   groups.setdefault(row['gtin'],[]).append(k)
 write(site/'price-index.json',{'updated_at':data.get('updated_at'),'observation_date':observed,'items':items,'comparable':groups})
 editions=[]
 for f in sorted(archives.glob('????-??-??.json'),reverse=True):
  row=read(f,{})
  if not isinstance(row,dict):continue
  row=edition_features.public_edition(row)
  entries=[{x:a.get(x) for x in ('title','url','source','category','published')}|({'retailer':a['deal'].get('retailer'),'price':a['deal'].get('price'),'history_key':a['deal'].get('history_key')} if isinstance(a.get('deal'),dict) else {}) for a in row.get('articles',[]) if isinstance(a,dict) and a.get('title') and a.get('url')]
  editions.append({'date':f.stem,'articles':entries})
 write(site/'search-index.json',{'editions':editions})
 return hidden_grocery_keys
