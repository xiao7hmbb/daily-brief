"""Deterministic publication audit; no inferred search counts."""
from collections import Counter
import re
from urllib.parse import urlsplit
from supplemental_deals import DOMAINS
ALIASES={name.casefold():name for name in DOMAINS}
ALIASES.update({'amazon':'Amazon Canada','amazon.ca':'Amazon Canada','walmart':'Walmart Canada','costco':'Costco Canada','best buy':'Best Buy Canada','bestbuy':'Best Buy Canada','best buy canada':'Best Buy Canada','staples':'Staples Canada','newegg':'Newegg Canada','superstore':'Real Canadian Superstore','longos':'Longo’s','adonis':'Adonis','zehrs':'Zehrs','your independent grocer':'Your Independent Grocer',"longo's":'Longo’s'})
def merchant(a):
 d=a.get('deal',{})
 for v in (d.get('retailer'),a.get('source')):
  if isinstance(v,str) and v.casefold() in ALIASES:return ALIASES[v.casefold()]
 try:
  h=urlsplit(a.get('url','')).hostname or ''
  if h=='bestbuy.ca' or h.endswith('.bestbuy.ca'):return 'Best Buy Canada'
  for name,domains in DOMAINS.items():
   if any(h==x or h.endswith('.'+x) for x in domains):return name
 except ValueError:pass
 m=re.match(r'^\s*\[([^\]]+)\]',a.get('title',''))
 if m and m[1].strip().casefold() in ALIASES:return ALIASES[m[1].strip().casefold()]
 return 'Unknown retailer'
def bump(row,key,n=1):
 row[key]=row.get(key,0)+n
def reject(row,reason):
 bump(row.setdefault('rejected',{}),reason)
def audit(candidates,selected,status):
 sources={};merchants={name:{'candidates':0,'selected':0,'rejected':{}} for name in ['Best Buy Canada',*DOMAINS,'Adonis','Zehrs','Your Independent Grocer','Unknown retailer']}
 queries={x['name']:dict(x,selected=0,selection_rejected={}) for x in status.get('source_results',[]) if x.get('kind')!='product'}
 chosen={id(a) for a in selected if a.get('category')=='消费折扣'}
 for a in candidates:
  source=a['source'];name=merchant(a);channel=a.get('_deal_channel','Unknown')
  row=sources.setdefault(source,{'candidates':0,'selected':0,'rejected':{}})
  mr=merchants.setdefault(name,{'candidates':0,'selected':0,'rejected':{}})
  q=queries.get(channel)
  for r in (row,mr):
   bump(r,'candidates')
   if a.get('deal',{}).get('reference_only'):bump(r,'reference_candidates')
  if id(a) in chosen:
   for r in (row,mr):
    bump(r,'selected')
    if a.get('deal',{}).get('reference_only'):bump(r,'reference_selected')
   if q:bump(q,'selected')
  else:
   reason=a.get('_selection_reason','not selected')
   for r in (row,mr):reject(r,reason)
   if q:bump(q['selection_rejected'],reason)
 for name,n in status.get('price_database',{}).get('by_source',{}).items():
  sources.setdefault(name,{'candidates':0,'selected':0,'rejected':{}})['price_records']=n
 coverage={}
 for name,query in status.get('merchant_queries',{}).items():
  q=queries.get(query,{})
  reported=status.get('chatgpt',{}).get('research',{}).get(name)
  coverage[name]={'index_status':q.get('status','not run'),'index_items':q.get('items',0),
                  'chatgpt_reported':reported is not None,'chatgpt_examined':reported.get('examined') if reported else None,
                  'merchant_price_candidates':merchants.get(name,{}).get('candidates',0)-merchants.get(name,{}).get('reference_candidates',0)}
 return {'version':1,'coverage':coverage,'sources':sources,'retailers':merchants,'queries':list(queries.values()),'chatgpt':status.get('chatgpt',{}),'discovery':status.get('discovery',{}),'selected':len(chosen),'notes':'Query items are parsed, recent results, not raw search hits; overlapping searches are not unique products. Unknown retailer is not inferred. Price records include non-sale quotes. ChatGPT research counts are self-reported when supplied.'}
