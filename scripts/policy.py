"""Public, neutral topic preferences and deterministic editorial ranking."""
import re, math
from deal_diagnostics import merchant as actual_merchant
from deal_categories import CATEGORIES as DEAL_CAPS, classify as deal_classify
from price_history import canonical
GROUPS={
 '个人生活': ['消费折扣','加拿大生活成本','加拿大税务与福利','加拿大移民','加拿大就业'],
 '加拿大社会': ['多伦多房地产','温哥华房地产','卡尔加里房地产','加拿大教育','加拿大医疗','加拿大法律','加拿大政策','加拿大交通与基建'],
 '科技与工程': ['AI 与科技','半导体与 EE','机器人','科学研究'],
 '财经与市场': ['美股','宏观金融','黄金与汇率','国际贸易'],
 '国际与社会': ['美国新闻','欧洲新闻','中国新闻','国际动态','人口与社会','医学与健康']}
CAPS={'个人生活':8,'加拿大社会':8,'科技与工程':8,'财经与市场':5,'国际与社会':6}
CATEGORY_GROUP={c:g for g,cs in GROUPS.items() for c in cs}
# Search feeds are constrained to named authoritative publishers, with longer
# lookback only for infrequently published official releases.
NEWS_SITES='(site:reuters.com OR site:apnews.com OR site:bbc.com)'
CA_SITES='(site:canada.ca OR site:cbc.ca OR site:ctvnews.ca OR site:statcan.gc.ca)'
QUERIES={
 '加拿大生活成本':['(Canada OR Ontario) (grocery prices OR electricity bills OR insurance premiums OR telecom prices OR cost of living) '+CA_SITES],
 '加拿大税务与福利':['(Canada OR Ontario) (CRA OR tax credit OR benefit OR rebate OR GST OR HST) '+CA_SITES],
 '多伦多房地产':['(Toronto OR GTA OR TRREB) (home sales OR housing market OR rent OR inventory OR home prices) (site:trreb.ca OR site:cbc.ca OR site:ctvnews.ca OR site:crea.ca OR site:cmhc-schl.gc.ca OR site:rentals.ca)'],
 '温哥华房地产':['(Vancouver OR GVR) (home sales OR housing market OR rent OR inventory OR home prices) (site:gvrealtors.ca OR site:cbc.ca OR site:ctvnews.ca OR site:crea.ca OR site:cmhc-schl.gc.ca OR site:rentals.ca)'],
 '卡尔加里房地产':['(Calgary OR CREB) (home sales OR housing market OR rent OR inventory OR home prices) (site:creb.com OR site:cbc.ca OR site:ctvnews.ca OR site:crea.ca OR site:cmhc-schl.gc.ca OR site:rentals.ca)'],
 '加拿大教育':['(Canada OR Ontario OR Toronto OR Alberta OR BC) (university OR tuition OR higher education OR student aid OR schools) '+CA_SITES],
 '加拿大医疗':['(Canada OR Ontario OR Alberta OR Vancouver) (health care OR hospital OR physician OR OHIP OR healthcare OR wait times) '+CA_SITES],
 '加拿大法律':['(Canada OR Ontario) (Supreme Court OR court ruling OR legislation OR new law OR legal rights) (site:scc-csc.ca OR site:canada.ca OR site:cbc.ca OR site:ontario.ca)'],
 '加拿大交通与基建':['(Canada OR Toronto OR Vancouver OR Calgary) (transit OR rail OR infrastructure OR airport OR subway OR highway) (site:canada.ca OR site:cbc.ca OR site:metrolinx.com OR site:translink.ca OR site:calgary.ca)'],
 '机器人':['(robotics OR humanoid robot OR robotaxi OR autonomous vehicle OR drone) (site:techcrunch.com OR site:spectrum.ieee.org OR site:reuters.com OR site:therobotreport.com OR site:bbc.com)'],
 '科学研究':['(research breakthrough OR study OR discovery OR scientific research) (site:nature.com OR site:science.org OR site:news.mit.edu OR site:phys.org OR site:utoronto.ca)'],
 '美股':['(Wall Street OR Nasdaq OR S&P 500 OR US stocks OR earnings OR Nvidia stock OR Apple stock OR Microsoft stock) (site:reuters.com OR site:apnews.com OR site:cnbc.com OR site:investor.gov) -ETF -bond -fund'],
 '黄金与汇率':['(gold price OR gold market OR Canadian dollar OR exchange rate OR currency market) (site:reuters.com OR site:bankofcanada.ca OR site:bbc.com OR site:kitco.com)'],
 '国际贸易':['(tariff OR trade agreement OR export controls OR supply chain OR WTO) '+NEWS_SITES],
 '美国新闻':['(United States OR US Congress OR White House OR US Supreme Court OR US economy) '+NEWS_SITES],
 '欧洲新闻':['(European Union OR Europe OR Germany OR France OR Britain OR ECB) '+NEWS_SITES],
 '中国新闻':['(China OR Chinese economy OR Beijing OR Chinese technology) '+NEWS_SITES],
 '人口与社会':['(population growth OR birth rate OR fertility OR ageing population OR demographic OR census) (site:statcan.gc.ca OR site:un.org OR site:oecd.org OR site:reuters.com OR site:bbc.com)'],
 '医学与健康':['(clinical trial OR medical research OR vaccine OR public health OR new treatment) (site:nih.gov OR site:who.int OR site:nejm.org OR site:thelancet.com OR site:bmj.com OR site:canada.ca)']}
CA=r'\b(canad\w*|ontario|toronto|vancouver|calgary|alberta|quebec|ottawa|british columbia|manitoba|saskatchewan|nova scotia|ircc|cra|ohip)\b'
HOUSE=r'\b(hous\w*|real estate|home sales|home prices|rent\w*|mortgage|condo\w*|mls|inventory)\b'
NEW_TOPICS={
 '加拿大生活成本':r'\b(cost of living|grocer\w*|food prices|utility bills|electricity bills|insurance premiums|telecom|phone plans|affordability|consumer prices)\b',
 '加拿大税务与福利':r'\b(cra|tax credit|tax relief|tax filing|rebate|benefit\w*|gst|hst|child benefit|income tax)\b',
 '多伦多房地产':r'\b(toronto|gta|trreb)\b',
 '温哥华房地产':r'\b(vancouver|gvrealtors|gvr)\b',
 '卡尔加里房地产':r'\b(calgary|creb)\b',
 '加拿大教育':r'\b(universit\w*|tuition|education|school\w*|college\w*|student aid|scholarship\w*)\b',
 '加拿大医疗':r'\b(health care|healthcare|hospital\w*|physician\w*|doctor\w*|ohip|wait times|nurs\w*)\b',
 '加拿大法律':r'\b(supreme court|court ruling|judge|legislation|new law|legal rights|court decision|lawsuit|bill [a-z]-\d+)\b',
 '加拿大交通与基建':r'\b(transit|rail\w*|infrastructure|airport|subway|highway|metrolinx|translink|transportation)\b',
 '机器人':r'\b(robot\w*|humanoid|autonomous vehicle|self-driving|drone\w*|waymo)\b',
 '科学研究':r'\b(research\w*|study|scientist\w*|discover\w*|breakthrough|experiment\w*|physics|materials science)\b',
 '美股':r'\b(wall street|nasdaq|s&p 500|u\.s\. stocks|us stocks|dow jones|earnings|stock market|shares|stocks|stock price)\b',
 '黄金与汇率':r'\b(gold|exchange rate|currency|canadian dollar|loonie|forex)\b',
 '国际贸易':r'\b(tariff\w*|trade deal|trade agreement|trade war|export control\w*|wto|supply chain|import duties)\b',
 '美国新闻':r'\b(united states|u\.s\.|us congress|white house|trump|america\w*|us supreme court|us economy)\b',
 '欧洲新闻':r'\b(europe\w*|eu\b|germany|german|france|french|britain|british|uk\b|ecb|italy|spain)\b',
 '中国新闻':r'\b(china|chinese|beijing|shanghai|hong kong)\b',
 '人口与社会':r'\b(population|demograph\w*|birth rate|fertility|ageing|aging|census|births|migration trend)\b',
 '医学与健康':r'\b(clinical trial|medical research|vaccine|public health|treatment|clinical study|disease|patient\w*|health study|drug approval)\b',
 '消费折扣':r'.+'}
INTEREST={'消费折扣':98,'加拿大移民':96,'加拿大就业':94,'加拿大生活成本':92,'加拿大税务与福利':87,'AI 与科技':92,'半导体与 EE':92,'多伦多房地产':88,'温哥华房地产':86,'卡尔加里房地产':86,'机器人':80,'美股':82,'黄金与汇率':82,'加拿大法律':80,'加拿大教育':80,'加拿大政策':78,'加拿大医疗':76,'加拿大交通与基建':72,'科学研究':76,'宏观金融':78,'国际贸易':80,'美国新闻':66,'欧洲新闻':55,'中国新闻':65,'国际动态':54,'人口与社会':58,'医学与健康':70}
OFFICIAL=r'\b(ircc|statistics canada|bank of canada|federal reserve|bls|nih|who|trreb|creb|greater vancouver realtors|government of canada)\b'
def matches(pattern,text):return bool(re.search(pattern,text,re.I))
def eligible(c,title,source,summary=''):
 t=title+' '+summary
 if c=='消费折扣':return True
 if c in ('多伦多房地产','温哥华房地产','卡尔加里房地产'):return matches(NEW_TOPICS[c],t+' '+source) and matches(HOUSE,t)
 if c in ('加拿大生活成本','加拿大税务与福利','加拿大教育','加拿大医疗','加拿大法律','加拿大交通与基建'):
  return matches(CA,t+' '+source) and matches(NEW_TOPICS[c],t)
 if c=='美股':
  return matches(NEW_TOPICS[c],t) and not matches(r'\b(etfs?|exchange.traded fund|bond funds?|treasury bonds?|mutual funds?|crypto|bitcoin)\b',title)
 if c in NEW_TOPICS:return matches(NEW_TOPICS[c],t)
 return None
def classify(c,title,source,summary=''):
 # Reclassify news into specific themes, not duplicate it across categories.
 t=title+' '+summary
 if c=='消费折扣':return c
 for target in ['多伦多房地产','温哥华房地产','卡尔加里房地产','加拿大税务与福利','加拿大生活成本','加拿大医疗','加拿大教育','加拿大法律','加拿大交通与基建','机器人','国际贸易','美股','黄金与汇率']:
  if eligible(target,title,source,summary):
   # Avoid cross-classifying a generic stock or trade reference in unrelated reports.
   if target in ('美股','黄金与汇率','国际贸易','机器人') and not matches(NEW_TOPICS[target],title):continue
   return target
 return c
def score(c,title,source,age,aggregated=False,deal=None):
 t=title
 personal=INTEREST.get(c,55)
 if matches(r'\b(spousal sponsorship|family reunification|permanent residenc\w*|citizenship|electrical engineer\w*|semiconductor jobs|engineering graduate\w*)\b',t):personal=100
 importance=72 if matches(r'\b(announc\w*|approv\w*|launch\w*|ban|cut\w*|reform\w*|record|major|decision|report|policy|earnings|rate|crisis|breakthrough)\b',t) else 47
 urgent=95 if matches(r'\b(deadline|expires?|ending|recall|effective immediately|last chance|limited time|applications open|takes effect)\b',t) else 35
 if deal:
  personal=deal.get('relevance',90);urgent=75 if deal.get('verified') else 42
  importance=deal.get('value_score',45)
 fresh=max(15,100-max(0,age)*1.25)
 trust=100 if matches(OFFICIAL,source) else (86 if not aggregated else 72)
 if deal and not deal.get('verified'):trust=55
 return round(.40*personal+.25*importance+.20*urgent+.10*fresh+.05*trust,2)
def global_score(a):
 t=a['title'];c=a['category']
 if c=='消费折扣':return -1
 importance=40
 if matches(r'\b(war|ceasefire|earthquake|major earthquake|election|president|central bank|interest rate|trade deal|tariff|invasion|summit|outbreak|global|economic crisis|gdp)\b',t):importance+=35
 if c in ('国际动态','美国新闻','欧洲新闻','中国新闻','国际贸易','宏观金融'):importance+=20
 return importance+.15*a.get('score',0)
def offer_identity(a):
 d=a.get('deal',{})
 if d.get('source_type')=='grocery_listing':
  return (a['source'],d.get('retailer') or a['source'],a['title'].casefold(),d.get('package_size'),d.get('price_unit'),d.get('location'),d.get('offer_terms'))
 if d.get('source_type')=='official_promotion' and d.get('sku'):
  return (a['source'],d['sku'],d.get('location',''),d.get('offer_terms',''))
 return (canonical(a['url']),)
def bestbuy_offer(a):
 d=a.get('deal',{})
 return any(re.search(r'\bbest\s*buy\b',str(v),re.I) for v in (a.get('source',''),d.get('retailer',''),d.get('seller',''))) or bool(re.search(r'^\[\s*best\s*buy\b',a.get('title',''),re.I))
def select(items,similar,max_news=35):
 ranked=sorted(items,key=lambda a:(a['score'],a['published']),reverse=True)
 # Separate independent budgets: categories compete only with their own kind.
 news=[];counts={};categories={};sources={}
 for a in ranked:
  c=a['category'];g=CATEGORY_GROUP.get(c,'国际与社会')
  if c=='消费折扣':continue
  if len(news)>=min(35,max_news):break
  if counts.get(g,0)>=CAPS[g] or categories.get(c,0)>=3 or sources.get(a['source'],0)>=6:continue
  if any(a['url']==b['url'] or similar(a['title'],b['title']) for b in news):continue
  news.append(a);counts[g]=counts.get(g,0)+1;categories[c]=categories.get(c,0)+1;sources[a['source']]=sources.get(a['source'],0)+1
 buckets={c:[] for c in DEAL_CAPS}
 seen=set()
 for a in sorted(ranked,key=lambda a:bool(a.get('deal',{}).get('reference_only'))):
  if a['category']!='消费折扣':continue
  d=a.get('deal',{});a['_selection_reason']='not selected'
  price=d.get('price');saving=d.get('saving_cad')
  if isinstance(price,bool) or isinstance(saving,bool) or not isinstance(price,(int,float)) or not isinstance(saving,(int,float)) or not math.isfinite(price) or not math.isfinite(saving) or price<=0 or saving<=0:a['_selection_reason']='invalid price or saving';continue
  regular=d.get('regular_price')
  if isinstance(regular,bool) or not isinstance(regular,(int,float)) or not math.isfinite(regular) or regular<=price or abs(regular-price-saving)>.021:a['_selection_reason']='invalid reference price';continue
  # Strict threshold, integer cents to avoid floating point at exactly 15%.
  if round(saving*100)*100<=round(regular*100)*15:a['_selection_reason']='discount <=15%';continue
  d['merchant_discount_pct']=round(saving/regular*100,2)
  c=d.get('product_category') or deal_classify(a['title'])
  if c not in buckets:a['_selection_reason']='unsupported product category';continue
  if offer_identity(a) in seen:a['_selection_reason']='duplicate listing';continue
  d['product_category']=c
  buckets[c].append(a);seen.add(offer_identity(a))
 grocery=select_deals({'Groceries':buckets['Groceries']},{'Groceries':DEAL_CAPS['Groceries']},200,similar)
 other=select_deals({c:b for c,b in buckets.items() if c!='Groceries'},{c:n for c,n in DEAL_CAPS.items() if c!='Groceries'},100,similar)
 return news+grocery+other

def select_deals(buckets,limits,total,similar):
 """One independent budget, with source balance and a section-local Best Buy cap."""
 offers=[];used={c:0 for c in limits};retailers={}
 # Compute identity and merchant once; incrementally block duplicates only
 # against selected offers. Preserve the previous greedy selection order,
 # section caps, non-transitive title comparison and exclusion priorities.
 rows=[a for bucket in buckets.values() for a in bucket]
 is_bb={id(a):bestbuy_offer(a) for a in rows}
 merchants={id(a):actual_merchant(a) for a in rows}
 identities={id(a):offer_identity(a) for a in rows}
 fields=('condition','package_size','price_unit','location','offer_terms')
 def merchant(a):
  name=merchants[id(a)]
  return 'Best Buy Canada' if is_bb[id(a)] else name if name!='Unknown retailer' else a['source']
 groups={id(a):(merchant(a),tuple(a['deal'].get(k) for k in fields)) for a in rows}
 blocked=set()
 def duplicate(a,b):
  if identities[id(a)]==identities[id(b)]:return True
  if groups[id(a)]!=groups[id(b)]:return False
  x,y=a['deal'],b['deal']
  if x.get('sku') and y.get('sku'):return x['sku']==y['sku']
  return similar(a['title'],b['title'])
 def block_duplicates(chosen):
  for remaining in buckets.values():
   for a in remaining:
    if id(a) not in blocked and duplicate(a,chosen):blocked.add(id(a))
 def cap(name):
  return {'Amazon Canada':20,'Costco Canada':15}.get(name,15)
 def count_bb():return retailers.get('Best Buy Canada',0)
 def add_until(target,want_bb=False,relax=False):
  while len(offers)<target:
   changed=False
   for c,limit in limits.items():
    if len(offers)>=target:break
    if used[c]>=limit:continue
    choice=None
    for idx,a in enumerate(buckets[c]):
     name=merchant(a)
     if is_bb[id(a)]!=want_bb:continue
     if want_bb:
      # 1 Best Buy per 4 other offers within this independent section.
      if count_bb()+1>(len(offers)-count_bb())//4:continue
     elif not relax and retailers.get(name,0)>=cap(name):continue
     if id(a) in blocked:continue
     key=(bool(a['deal'].get('reference_only')),retailers.get(name,0),-a['score'])
     if choice is None or key<choice[0]:choice=(key,idx)
    if choice is None:continue
    a=buckets[c].pop(choice[1]);name=merchant(a)
    offers.append(a);used[c]+=1;retailers[name]=retailers.get(name,0)+1;changed=True
    block_duplicates(a)
   if not changed:break
 # Prefer independent merchants; reserve space for up to 20% Best Buy.
 nonbb_target=total-total//5
 add_until(nonbb_target)
 add_until(nonbb_target,relax=True)
 add_until(total,want_bb=True)
 # Only non-Best-Buy can fill any remaining gaps, then allow Best Buy
 # if the increased non-Best-Buy count supports another slot.
 add_until(total,relax=True)
 add_until(total,want_bb=True)
 assert count_bb()*5<=len(offers)
 for c,remaining in buckets.items():
  for a in remaining:
   if id(a) in blocked:reason='duplicate or similar listing at same retailer'
   elif used[c]>=limits[c]:reason='product category cap'
   elif is_bb[id(a)] and (count_bb()+1)>(len(offers)-count_bb())//4:reason='Best Buy 20% cap'
   elif len(offers)>=total:reason='section capacity'
   else:reason='not selected after balancing'
   a['_selection_reason']=reason

 return offers

def featured(articles):
 personal=[a for a in articles if a['category']!='消费折扣' and CATEGORY_GROUP.get(a['category']) in ('个人生活','加拿大社会','科技与工程') and a.get('score',0)>=65]
 personal.sort(key=lambda a:a.get('score',0),reverse=True)
 picks=[a['url'] for a in personal[:4]]
 global_candidates=[a for a in articles if a['url'] not in picks and a['category']!='消费折扣']
 lead=max(global_candidates,key=global_score,default=None)
 return {'personal':picks,'global':lead['url'] if lead else None}
