"""Read the documented, public Ontario weekly-deal RSS from Bidou.

No private API, catalogue enumeration, or inferred regular prices. Parse only
explicit item-level evidence; an unfamiliar feed format fails closed.
"""
import datetime as dt, email.utils, html, re, xml.etree.ElementTree as ET
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from deal_categories import classify
from supplemental_deals import number
URL='https://bidou.store/flux/rabais-on-en.xml'
TZ=ZoneInfo('America/Toronto')
RETAILERS={'no frills':'No Frills','nofrills':'No Frills','loblaws':'Loblaws','superstore':'Real Canadian Superstore','real canadian superstore':'Real Canadian Superstore','rcss':'Real Canadian Superstore','food basics':'Food Basics','foodbasics':'Food Basics','metro':'Metro','freshco':'FreshCo','sobeys':'Sobeys','fortinos':'Fortinos','foodland':'Foodland','walmart':'Walmart Canada','walmart canada':'Walmart Canada','giant tiger':'Giant Tiger','adonis':'Adonis','zehrs':'Zehrs','your independent grocer':'Your Independent Grocer'}
def plain(s):
 return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',s or ''))).strip()
def date(s):
 if not s:return None
 try:return dt.datetime.fromisoformat(s.replace('Z','+00:00'))
 except ValueError:
  try:return email.utils.parsedate_to_datetime(s)
  except (ValueError,TypeError):return None
def amount(s):
 if not s:return None
 m=re.fullmatch(r'\s*(?:C(?:AD)?\s*)?\$?\s*(\d{1,5}(?:\.\d{1,2})?)\s*(?:CAD)?\s*',s,re.I)
 return number(float(m.group(1))) if m else None
def parse(raw,now,score):
 root=ET.fromstring(raw);offers=[];observations=[];reasons={};seen=set();tags=set();items=0
 def reject(k):reasons[k]=reasons.get(k,0)+1
 for node in root.iter():
  if node.tag.split('}')[-1] not in ('item','entry'):continue
  items+=1
  fields={}
  for x in node:
   k=x.tag.split('}')[-1].lower().replace('-','_')
   tags.add(k);fields[k]=plain(''.join(x.itertext())) or x.attrib.get('href','')
  def val(*keys):return next((fields[k] for k in keys if fields.get(k)),'')
  title=val('product_name','name','title');desc=val('description','summary','content','encoded');text=title+' | '+desc
  link=val('link')
  try:
   parsed=urlsplit(link)
   if parsed.scheme!='https' or parsed.hostname not in ('bidou.store','www.bidou.store') or parsed.username or parsed.password:raise ValueError()
  except ValueError:reject('invalid source URL');continue
  retailer=RETAILERS.get(val('retailer','merchant','store','banner').casefold())
  if not retailer:
   # Require named retailer attached to the item rather than finding
   # an incidental shop name in a generic description.
   m=re.search(r'(?:\b(?:at|chez|retailer|store|banner|merchant)\s*[:=]?\s*|\[)('+ '|'.join(re.escape(x) for x in sorted(RETAILERS,key=len,reverse=True))+r')\b',text,re.I)
   if m:retailer=RETAILERS[m.group(1).casefold()]
  if not retailer:reject('retailer not identified');continue
  observed=date(val('observed_at','observation_date','price_date','pubdate','published','updated'))
  if not observed:reject('missing price date');continue
  if observed.tzinfo is None:observed=observed.replace(tzinfo=TZ)
  age=(now-observed).total_seconds()
  if not -300<=age<=48*3600:reject('stale or future price date');continue
  expiry_raw=val('expires_at','valid_until','end_date','sale_end','expiry')
  if not expiry_raw:
   m=re.search(r'\b(?:valid until|until|expires?|ends?)\s*[:→]?\s*(\d{4}-\d{2}-\d{2})\b',desc,re.I)
   if m:expiry_raw=m.group(1)
  expiry=date(expiry_raw)
  if expiry:
   if re.fullmatch(r'\d{4}-\d{2}-\d{2}',expiry_raw):expiry=expiry.replace(tzinfo=TZ)+dt.timedelta(days=1)
   elif expiry.tzinfo is None:expiry=expiry.replace(tzinfo=TZ)
   if expiry<=now:reject('expired offer');continue
  if expiry_raw and not expiry:reject('unparseable expiry');continue
  start_raw=val('valid_from','start_date','sale_start')
  if start_raw:
   start=date(start_raw)
   if not start:reject('unparseable start date');continue
   if start.tzinfo is None:start=start.replace(tzinfo=TZ)
   if start>now:reject('not yet valid');continue
  if re.search(r'\b(estimated|to confirm in store|not found|out of stock|expired|after coupon|points|multi.buy|[2-9]\s+for\s+\$)\b',text+' '+val('confidence','status','offer_terms'),re.I):reject('unconfirmed or conditional price');continue
  # Only fresh, explicitly confirmed/dates-bounded prices. Publication date
  # alone cannot certify that a previous week's deal is still active.
  if not expiry and not re.search(r'\bconfirmed(?: price)?\b',val('confidence','status')+' '+desc,re.I):
   reject('no current validity or confidence');continue
  p=amount(val('sale_price','current_price','price','special_price'))
  r=amount(val('regular_price','original_price','reference_price'))
  if p is None:
   m=re.search(r'\b(?:sale price|current price|now|special price|price)\s*[:=]?\s*(C?\$\s*\d+(?:\.\d{1,2})?)',desc,re.I)
   if m:p=amount(m.group(1).replace(' ',''))
  if r is None:
   m=re.search(r'\b(?:regular price|reference price|original price|was|regular)\s*[:=]?\s*(C?\$\s*\d+(?:\.\d{1,2})?)',desc,re.I)
   if m:r=amount(m.group(1).replace(' ',''))
  # Actual Ontario RSS: "$3.50 (reg. $7.98) at retailer, until YYYY-MM-DD".
  paired=False
  m=re.search(r'(\$\s*\d+(?:\.\d{1,2})?)\s*(?:/\s*(kg|lb|each))?\s*\(\s*reg\.?\s*(\$\s*\d+(?:\.\d{1,2})?)\s*(?:/\s*(kg|lb|each))?\s*\)\s+at\s+',desc,re.I)
  if m:
   u1=(m.group(2) or '').casefold();u2=(m.group(4) or '').casefold()
   if u1!=u2:reject('ambiguous reference price unit');continue
   p=amount(m.group(1).replace(' ',''));r=amount(m.group(3).replace(' ',''));paired=True
   paired_unit=u1
  if p is None:
   # A single adjacent, explicitly labelled pair, not arbitrary money.
   m=re.search(r'(C?\$\s*\d+(?:\.\d{1,2})?)\s*\(?\s*(?:was|regular(?: price)?)\s*[:=]?\s*(C?\$\s*\d+(?:\.\d{1,2})?)',text,re.I)
   if m:p=amount(m.group(1).replace(' ',''));r=amount(m.group(2).replace(' ',''))
  if p is None:reject('missing explicit sale price');continue
  product=val('product_name','name') or re.split(r':\s*\$|\s+[–—|]\s+|\s+at\s+(?:'+ '|'.join(re.escape(x) for x in sorted(RETAILERS,key=len,reverse=True))+r')\b',title,maxsplit=1,flags=re.I)[0].strip()
  if classify(product)!='Groceries':reject('unrecognized grocery category');continue
  size=val('package_size','size','format')
  if not size:
   m=re.search(r'\b\d+(?:[.,]\d+)?(?:\s*[-–]\s*\d+(?:[.,]\d+)?)?\s*(?:kg|g|ml|l|lb|oz|pack|pk|ct|count)\b',product,re.I)
   if m:size=m.group(0)
  unit=val('price_unit','unit').casefold() or (paired_unit if paired else '')
  if unit in ('ea','unit','item'):unit='each'
  if not unit:
   if re.search(r'\$\s*\d+(?:\.\d+)?\s*/\s*kg\b',text,re.I):unit='kg'
   elif re.search(r'\$\s*\d+(?:\.\d+)?\s*/\s*lb\b',text,re.I):unit='lb'
   elif size:unit='pack'
  if unit in ('kg','lb') and not size:size='Variable weight'
  if r is not None and r<=p:r=None
  # Explicit source-reported price pairs are usable even if package size is
  # unstated; isolate such events from comparable history. Price-only rows
  # still require an identifiable package or weight unit.
  ambiguous=not size or bool(re.search(r'\d\s*[-–]\s*\d',size)) or unit not in ('pack','each','kg','lb')
  if ambiguous and not (paired and r and expiry and re.search(r'Price recorded by Bidou',desc,re.I)):
   reject('missing exact package or price unit');continue
  if ambiguous:
   size=size or 'Package size not stated';unit=unit if unit in ('kg','lb','each') else 'listed'
  scope='Ontario (Bidou regional price; local store unverified)'
  terms='Source-reported regional offer; confirm local price'
  d=dict(price=p,regular_price=r,saving_cad=round(r-p,2) if r else None,currency='CAD',retailer=retailer,condition='new',stock='Stock unverified',verified=False,kind='Bidou RSS',source_type='grocery_listing',location=scope,package_size=size,price_unit=unit,offer_terms=terms,price_scope='unknown',observed_at=observed.isoformat(),price_basis='Bidou RSS; source-reported price and reference; Ontario',product_category='Groceries',evidence='Bidou, price date '+observed.astimezone(TZ).date().isoformat(),relevance=95,value_score=min(95,45+(r-p)/r*100) if r else 45)
  if ambiguous:d['offer_terms']+='; package/unit as listed, not independently comparable'
  if expiry:d['expires_at']=expiry.isoformat()
  a=dict(category='消费折扣',title=product,source='Bidou',url=link,published=observed.isoformat(),score=score('消费折扣',product,'Bidou',0,deal=d),aggregated=False,deal=d,_deal_channel='Bidou Ontario RSS')
  key=(retailer,product.casefold(),size,unit,scope)
  if key in seen:reject('duplicate grocery listing');continue
  seen.add(key)
  if r is None:observations.append(a);reject('price only; reference unavailable')
  else:offers.append(a)
 return {'items':items,'offers':offers,'observations':observations,'rejected':reasons,'fields':sorted(tags)}
