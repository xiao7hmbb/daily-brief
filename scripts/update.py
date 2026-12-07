#!/usr/bin/env python3
"""Fetch public news feeds, rank/deduplicate, and build a self-contained static page."""
import argparse, concurrent.futures, contextlib, datetime as dt, email.utils, html, json, math, re, sys, threading, unicodedata, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path
from zoneinfo import ZoneInfo
from market import load_fx,cad_quote,gold_changes
import policy
import deals
import deal_diagnostics
from deal_categories import CATEGORIES as DEAL_CATEGORIES
import edition_features
ROOT=Path(__file__).resolve().parents[1]; DATA=ROOT/'site/data.json'; TEMPLATE=ROOT/'site/template.html'; OUTPUT=ROOT/'site/index.html'
UTC=dt.timezone.utc
NEWS_WORKERS=12
# Headline feeds and deal discovery both query this host.
GOOGLE_NEWS_REQUESTS=threading.BoundedSemaphore(NEWS_WORKERS)
CATEGORIES={
 'AI 与科技': ['(OpenAI OR ChatGPT OR AI Agent) (site:reuters.com OR site:openai.com OR site:bbc.com OR site:techcrunch.com)','(OpenAI OR 人工智能 OR 智能体) (site:caixin.com OR site:zaobao.com.sg OR site:reuters.com)'],
 '半导体与 EE':['(Nvidia OR AMD OR semiconductor OR FPGA OR electrical engineering OR power grid) (site:reuters.com OR site:ieee.org OR site:nvidia.com OR site:amd.com)','(英伟达 OR 半导体 OR 芯片 OR 电力系统) (site:zaobao.com.sg OR site:caixin.com OR site:reuters.com)'],
 '宏观金融':['(Federal Reserve OR Bank of Canada OR gold OR inflation OR jobs report) (site:reuters.com OR site:federalreserve.gov OR site:bankofcanada.ca OR site:bls.gov)','(美联储 OR 黄金 OR 通胀 OR 加息 OR 加拿大央行) (site:zaobao.com.sg OR site:caixin.com OR site:reuters.com)'],
 '加拿大移民':['(IRCC OR immigration OR spousal sponsorship OR permanent resident OR citizenship) (site:canada.ca OR site:cbc.ca OR site:cicnews.com OR site:ctvnews.ca)'],
 '加拿大政策':['(Canada OR Ontario) (tariff OR policy OR budget OR trade) (site:canada.ca OR site:reuters.com OR site:cbc.ca OR site:ontario.ca)'],
 '加拿大就业':['(Ontario OR Toronto OR Canada) (employment OR hiring OR layoffs OR housing OR wages OR electricity) (site:statcan.gc.ca OR site:cbc.ca OR site:reuters.com OR site:ontario.ca OR site:ieso.ca)'],
 '国际动态':['(Canada OR United States OR China OR international) (site:reuters.com OR site:apnews.com OR site:bbc.com)','(美国 OR 加拿大 OR 中国 OR 国际经济) (site:zaobao.com.sg OR site:caixin.com OR site:reuters.com)']}
DIRECT=[('宏观金融','加拿大央行','https://www.bankofcanada.ca/content_type/press-releases/feed/'),('加拿大就业','加拿大统计局','https://www150.statcan.gc.ca/n1/rss/dai-quo/10000-eng.atom'),('AI 与科技','OpenAI','https://openai.com/news/rss.xml')]
# Publisher-provided feeds prioritize genuine articles and readable descriptions.
DIRECT += [
 ('加拿大移民','IRCC','https://api.io.canada.ca/io-server/gc/news/en/v2?dept=departmentofcitizenshipandimmigration&sort=publishedDate&orderBy=desc&publishedDate%3E=2021-07-23&pick=50&format=atom&atomtitle=IRCC'),
 ('宏观金融','Federal Reserve','https://www.federalreserve.gov/feeds/press_all.xml'),
 ('宏观金融','BLS','https://www.bls.gov/feed/bls_latest.rss'),
 ('AI 与科技','TechCrunch','https://techcrunch.com/feed/'),
 ('AI 与科技','BBC Technology','https://feeds.bbci.co.uk/news/technology/rss.xml'),
 ('宏观金融','BBC Business','https://feeds.bbci.co.uk/news/business/rss.xml'),
 ('国际动态','BBC World','https://feeds.bbci.co.uk/news/world/rss.xml'),
 ('加拿大政策','CBC','https://www.cbc.ca/cmlink/rss-politics'),
 ('加拿大就业','CBC','https://www.cbc.ca/cmlink/rss-business'),
 ('加拿大就业','CBC Toronto','https://www.cbc.ca/cmlink/rss-canada-toronto'),
 ('半导体与 EE','IEEE Spectrum','https://spectrum.ieee.org/feeds/feed.rss'),
 ('半导体与 EE','NVIDIA','https://blogs.nvidia.com/feed/'),
 ('加拿大移民','CIC News','https://www.cicnews.com/feed')
]
CATEGORIES.update(policy.QUERIES)
DIRECT += [('多伦多房地产','TRREB','https://trreb.ca/category/market-news/feed/'),('科学研究','MIT News','https://news.mit.edu/rss/feed'),('机器人','The Robot Report','https://www.therobotreport.com/feed/'),('美国新闻','BBC US & Canada','https://feeds.bbci.co.uk/news/world/us_and_canada/rss.xml'),('欧洲新闻','BBC Europe','https://feeds.bbci.co.uk/news/world/europe/rss.xml'),('医学与健康','BBC Health','https://feeds.bbci.co.uk/news/health/rss.xml')]
MAX_NEWS=35; HOURS=48; PER_CATEGORY=3
ARCHIVE=ROOT/'site/archive'
TZ=ZoneInfo('Asia/Taipei')
TOPICS={
 '加拿大移民':r'\b(ircc|immigration|immigrant|visa|citizenship|permanent residen|spousal|express entry|study permit|work permit|refugee|newcomer|international student)|移民|签证|团聚|永久居民|学签|工签|入籍',
 'AI 与科技':r'\b(ai\b|artificial intelligence|openai|chatgpt|anthropic|gemini|agentic|agent\b|llm|codex|robot|machine learning)|人工智能|大模型|智能体|机器人',
 '半导体与 EE':r'\b(nvidia|amd\b|intel|tsmc|semiconductor|chip|silicon|fpga|asic|power grid|electric grid|electricity|electrical|data cent[er]|data centre|gpu|power system)|半导体|芯片|英伟达|电力|电网|电子工程|数据中心',
 '宏观金融':r'\b(fed\b|federal reserve|bank of canada|inflation|interest rate|gold\b|treasur|bond\b|stocks\b|markets\b|econom|gdp\b|jobs report|payroll|unemployment|central bank|dollar\b|oil\b)|黄金|美联储|央行|通胀|利率|经济|股市|美元|非农',
 '加拿大就业':r'\b(employ|unemploy|jobs\b|hiring|layoff|labour|labor|wages|salary|housing|rent\b|home prices|affordab|cost of living|manufactur|electricity|power grid)|就业|工资|薪资|裁员|招聘|房价|租金|生活成本|制造业',
 '加拿大政策':r'\b(canad|ontario|toronto|carney|ottawa|quebec|alberta|british columbia|tariff|trade)|加拿大|安省|多伦多|关税|贸易',
 '国际动态':r'\b(us\b|u\.s\.|united states|china|canad|trump|europe|global|japan|ukraine|russia|trade|iran|united nations|tariff)|美国|中国|加拿大|国际|欧洲|全球|关税'
}
TOPICS.update(policy.NEW_TOPICS)
SPORTS=re.compile(r'\b(sports?|athlet(?:e|es|ics)|olympic\w*|paralympic\w*|baseball|basketball|football|soccer|hockey|cricket|tennis|rugby|golf|volleyball|badminton|boxing|wrestling|formula (?:one|1)|motorsport|NHL|NBA|WNBA|NFL|MLB|FIFA|UEFA|NCAA|MLS soccer|world cup|premier league|champions league|stanley cup|super bowl|salary cap|playoffs|playoff|head coach|grand slam|team canada|toronto maple leafs|blue jays|raptors|canucks|flames|oilers)\b',re.I)
def relevant(category,title,source,summary=''):
 if category!='消费折扣' and (SPORTS.search(title) or re.search(r'\bsports?\b',source,re.I)):return False
 text=(title+' '+summary).lower()
 if re.search(r'help center|developer community|ieee xplore|forum|support article',source,re.I):return False
 if re.search(r'\b(faq|billing & payment|prepare to apply|getting started|invitation to media|hall of famer)\b|^nc-\d+|\bhead coach\b',title,re.I):return False
 special=policy.eligible(category,title,source,summary)
 if special is not None:return special
 # IRCC's own news releases can be trusted as immigration-domain material.
 if category=='加拿大移民' and source=='IRCC':return True
 return bool(re.search(TOPICS[category],text,re.I))
def excerpt(text,limit=150):
 # Only use short publisher-supplied descriptions; never reproduce a full story.
 text=clean(text)
 if len(text)<=limit:return text
 return text[:limit].rstrip()+'…'
def edition_day(data):
 t=timestamp(data.get('updated_at') or '')
 return t.astimezone(TZ).date().isoformat() if t else None
def archive_version(data):
 if data.get('mode')!='live' or not edition_day(data):return
 import hashlib
 stamp=timestamp(data['updated_at']).astimezone(TZ)
 body=json.dumps(data,ensure_ascii=False,indent=2)
 digest=hashlib.sha256(body.encode('utf-8')).hexdigest()[:16]
 folder=ARCHIVE/'versions'/stamp.date().isoformat()
 folder.mkdir(parents=True,exist_ok=True)
 name=stamp.strftime('%H%M%S-%f')+'-'+digest+'.json'
 path=folder/name
 # Re-saving an identical edition is idempotent; never replace a version.
 if not path.exists():path.write_text(body,encoding='utf-8')
 return path
def archive_snapshot(data):
 if data.get('mode')!='live' or not edition_day(data):return
 archive_version(data)
 day=edition_day(data)
 (ARCHIVE/(day+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
def archive_index(keep_latest_for=None):
 ARCHIVE.mkdir(parents=True,exist_ok=True)
 entries=[]
 for p in sorted(ARCHIVE.glob('????-??-??.json'),reverse=True):
  try:
   d=json.loads(p.read_text(encoding='utf-8'))
   if edition_day(d)!=p.stem:continue
   # Migrate the last retained edition of every legacy date.
   current=archive_version(d)
   versions=[]
   if current:
    for v in current.parent.glob('*.json'):
     if p.stem==keep_latest_for and v!=current and re.fullmatch(r'\d{6}-\d{6}-[a-f0-9]{16}\.json',v.name):
      v.unlink()
      continue
     try:
      row=json.loads(v.read_text(encoding='utf-8'))
      if row.get('mode')!='live' or edition_day(row)!=p.stem:continue
      versions.append({'path':v.relative_to(ARCHIVE).as_posix(),'updated_at':row['updated_at'],'count':len(row.get('articles',[])),'latest':v==current})
     except (OSError,ValueError,KeyError):continue
    versions.sort(key=lambda x:(timestamp(x['updated_at']),x['latest'],x['path']),reverse=True)
   g=d.get('gold') or {};fx=d.get('fx') or {}
   entries.append({'date':p.stem,'count':len(d.get('articles',[])),'news_count':sum(a.get('category')!='消费折扣' for a in d.get('articles',[])),'gold':g.get('cny_g'),'cad_cny':fx.get('cad_cny'),'updated_at':d.get('updated_at'),'versions':versions})
  except (OSError,ValueError):continue
 (ARCHIVE/'index.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2),encoding='utf-8')
 return entries

def get(url):
 req=urllib.request.Request(url,headers={'User-Agent':'DailyBrief/1.0 (public RSS reader)','Accept':'application/rss+xml, application/atom+xml, application/json, text/xml, */*'})
 limit=GOOGLE_NEWS_REQUESTS if urllib.parse.urlsplit(url).hostname=='news.google.com' else contextlib.nullcontext()
 with limit, urllib.request.urlopen(req,timeout=18) as response:
  body=response.read(4_000_001)
  if len(body)>4_000_000:raise ValueError('feed response exceeds size limit')
  return body
def clean(text):return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]*>',' ',text or ''))).strip()
def child(node,name):
 for x in node:
  if x.tag.split('}')[-1]==name:return x
 return None
def val(node,*names):
 for name in names:
  x=child(node,name)
  if x is not None:
   v=''.join(x.itertext()).strip()
   if v:return v
 return ''
def timestamp(s):
 try:d=dt.datetime.fromisoformat((s or '').replace('Z','+00:00'))
 except ValueError:
  try:d=email.utils.parsedate_to_datetime(s)
  except (TypeError,ValueError):return None
 return (d if d.tzinfo else d.replace(tzinfo=UTC)).astimezone(UTC)
def rss_url(q):return 'https://news.google.com/rss/search?'+urllib.parse.urlencode({'q':q+' when:2d','hl':'en-CA','gl':'CA','ceid':'CA:en'})
def parse_feed(raw,category,source,aggregated,now):
 root=ET.fromstring(raw);result=[];feed_category=category
 for node in root.iter():
  if node.tag.split('}')[-1] not in ('item','entry'):continue
  category=feed_category
  title=clean(val(node,'title')); date=timestamp(val(node,'pubDate','published','updated','date')); url=val(node,'link');ln=child(node,'link')
  if ln is not None and not url:url=ln.attrib.get('href','')
  if not title or not date or not url.startswith(('https://','http://')):continue
  if feed_category!='消费折扣' and (SPORTS.search(title) or re.search(r'/sports?(?:/|\?|$)',url,re.I)):continue
  age=(now-date).total_seconds()/3600
  horizon=168 if feed_category in ('多伦多房地产','温哥华房地产','卡尔加里房地产','科学研究','医学与健康','加拿大法律','加拿大税务与福利') else HOURS
  if not -2<=age<=horizon:continue
  publisher=clean(val(node,'source')) if aggregated else source
  publisher=publisher or '新闻源'
  if aggregated and title.endswith(' - '+publisher):title=title[:-len(publisher)-3]
  # Google News RSS descriptions usually consist of related links, not factual summaries.
  summary='' if aggregated else excerpt(val(node,'description','summary','content'))
  if not relevant(category,title,publisher,summary):continue
  if category not in ('加拿大移民','消费折扣') and re.search(TOPICS['加拿大移民'],title,re.I):category='加拿大移民'
  elif category in ('宏观金融','国际动态','AI 与科技') and re.search(TOPICS['半导体与 EE'],title,re.I) and not re.search(r'\b(stocks|market|shares|dollar)\b',title,re.I):category='半导体与 EE'
  category=policy.classify(category,title,publisher,summary)
  if summary==title:summary=''
  score=policy.score(category,title,publisher,age,aggregated)
  entry=dict(category=category,title=title,summary=summary,source=publisher,url=url,published=date.isoformat(),score=round(score,2),aggregated=aggregated)
  if category=='消费折扣' and not aggregated:
   entry['_deal_description']=val(node,'description','summary','content')[:4000]
  result.append(entry)
 return result
def fingerprint(s):return ''.join(c for c in unicodedata.normalize('NFKC',s).casefold() if c.isalnum())
def similar(a,b):
 a,b=fingerprint(a),fingerprint(b)
 if a==b:return True
 if min(len(a),len(b))<10:return False
 if a in b or b in a:return min(len(a),len(b))/max(len(a),len(b))>.72
 x={a[i:i+3] for i in range(len(a)-2)};y={b[i:i+3] for i in range(len(b)-2)}
 return len(x&y)/max(1,len(x|y))>.62
def rank(items):
 eligible=[]
 for a in items:
  if relevant(a['category'],a['title'],a['source'],a.get('summary','')):eligible.append(a)
  elif a['category']=='消费折扣':a['_selection_reason']='relevance filter'
 return policy.select(eligible,similar,MAX_NEWS)
def cad_fx(old,rows=None):
 today=dt.datetime.now(TZ).date()
 return cad_quote(rows if rows is not None else load_fx(get,today),today)
def gold(old):
 d=json.loads(get('https://xaus.com/api/v1/spot?currency=CNY&unit=gram'))
 x=d['xau'];p=float(x['price']);usd=float(d['spot_usd_oz']);fx=float(d['fx_rate']);as_of=d.get('price_as_of') or d.get('updated_at')
 if x['currency']!='CNY' or x['unit']!='gram' or not timestamp(as_of or '') or not all(math.isfinite(v) and v>0 for v in [p,usd,fx]) or abs(p-usd*fx/31.1034768)>max(0.1,p*.005):raise ValueError('Invalid quote or unit')
 stale=bool(d.get('stale') or d.get('fx_stale') or d.get('data_state',{}).get('status')=='stale')
 result={'cny_g':round(p,2),'usd_oz':usd,'fx':fx,'as_of':as_of,'stale':stale}
 if old and not stale and not old.get('stale') and old.get('cny_g') and timestamp(old.get('as_of','')):
  elapsed=(timestamp(as_of)-timestamp(old['as_of'])).total_seconds()/3600
  if 18<=elapsed<=30:result['change_pct']=round((p/old['cny_g']-1)*100,2)
 return result
def base_reader_fields(articles,old_articles):
 old={(a.get('url'),a.get('published')):a for a in old_articles}
 for a in articles:
  a.pop('_feed_text',None)
  previous=old.get((a.get('url'),a.get('published')),{})
  if previous.get('reader_kind') in ('official','brief') and previous.get('reader_text'):
   for k in ('reader_kind','reader_text','reader_note'):a[k]=previous.get(k,'')
  else:
   a.update(reader_kind='summary',reader_text='',reader_note='')
 return articles
def build(data):
 import personal_index
 data=edition_features.public_edition(data)
 hidden_grocery_keys=personal_index.build(data)
 data.setdefault('groups',policy.GROUPS)
 data.setdefault('deal_categories',[c for c in DEAL_CATEGORIES if edition_features.GROCERIES_ENABLED or c!='Groceries'])
 data.setdefault('featured',policy.featured(data['articles']))
 today=dt.datetime.now(TZ).date().isoformat()
 keep_latest=today if data.get('mode')=='live' and edition_day(data)==today else None
 payload=json.dumps(dict(data,archive=archive_index(keep_latest),features={'groceries':edition_features.GROCERIES_ENABLED,'fuel':edition_features.FUEL_ENABLED},hidden_grocery_keys=hidden_grocery_keys),ensure_ascii=False,separators=(',',':'))
 # Explicit escaping for embedded JSON.
 payload=payload.replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
 OUTPUT.write_text(TEMPLATE.read_text(encoding='utf-8').replace('__DATA__',payload),encoding='utf-8')
def collect_news(old,now):
 tasks=[(c,s,u,False) for c,s,u in DIRECT]+[(c,'Google News',rss_url(q if edition_features.GROCERIES_ENABLED else q.replace('grocery prices OR ','')),True) for c,qs in CATEGORIES.items() for q in qs if not re.search(r'[\u3400-\u9fff]',q)]
 warnings=[];items=[];failed=0;ok=0
 def run(task):
  c,s,u,a=task;return parse_feed(get(u),c,s,a,now)
 with concurrent.futures.ThreadPoolExecutor(max_workers=NEWS_WORKERS) as pool:
  futures={pool.submit(run,t):t for t in tasks}
  for f in concurrent.futures.as_completed(futures):
   try:items+=f.result();ok+=1
   except Exception as ex:failed+=1;print(f'Feed failed: {futures[f][0]} ({type(ex).__name__})',file=sys.stderr)
 if failed:warnings.append(f'{failed} of {len(tasks)} news feeds unavailable; coverage may be incomplete.')
 if not ok:
  articles=rank([a for a in old['articles'] if a.get('category')!='消费折扣']);warnings.append('All news feeds failed; showing the previous edition. Check publication dates.')
 else:
  recent=[dict(a,score=policy.score(a['category'],a['title'],a['source'],(now-timestamp(a['published'])).total_seconds()/3600,a.get('aggregated',False))) for a in old['articles'] if a.get('category')!='消费折扣' and old.get('mode')!='preview' and timestamp(a.get('published','')) and 0<=(now-timestamp(a['published'])).total_seconds()/3600<=HOURS]
  articles=rank(items+recent)
  if not articles:warnings.append('No relevant stories found in the last 48 hours.')
 return articles,ok,len(tasks),warnings

def collect_market(old,now):
 warnings=[]
 try:g=gold(old.get('gold'))
 except Exception as ex:
  g=dict(old['gold'],stale=True) if old.get('gold') else None
  warnings.append('Gold quote unavailable or invalid; any retained quote is marked stale.');print('Gold failed:',type(ex).__name__,file=sys.stderr)
 if g and g.get('stale'):warnings.append('Gold or underlying FX data is stale; check quote time.')
 rows={}
 try:
  rows=load_fx(get,now.date());fx=cad_fx(old.get('fx'),rows)
 except Exception as ex:
  fx=dict(old['fx'],stale=True) if old.get('fx') else None
  warnings.append('CAD/CNY unavailable; any retained rate is marked stale.')
  print('CAD/CNY failed:',type(ex).__name__,file=sys.stderr)
 if g and not g.get('stale'):
  try:
   g['changes']=gold_changes(get,g,rows,timestamp(g['as_of']).date())
   g['change_basis']='Current CNY/g spot vs historical XAU/USD close converted with same-day BoC FX'
   if len(g['changes'])<3:warnings.append('Some historical gold comparisons are unavailable.')
  except Exception as ex:
   g['changes']={};warnings.append('Historical gold comparisons unavailable.');print('Gold history failed:',type(ex).__name__,file=sys.stderr)
 return g,fx,warnings

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--build-only',action='store_true');args=parser.parse_args()
 old=json.loads(DATA.read_text(encoding='utf-8')) if DATA.exists() else {'articles':[],'gold':None}
 if args.build_only:
  for a in old['articles']:a.pop('title_zh',None)
  DATA.write_text(json.dumps(old,ensure_ascii=False,indent=2),encoding='utf-8');archive_snapshot(old);build(old);return
 # Preserve the previous edition before overwriting; keep immutable versions plus a latest-per-day alias.
 archive_snapshot(old)
 now=dt.datetime.now(UTC)
 # These stages read independent inputs. Merge results before rendering or publishing.
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
  news_task=pool.submit(collect_news,old,now)
  market_task=pool.submit(collect_market,old,now)
  deal_task=pool.submit(deals.collect,get,now,parse_feed,policy.score)
  articles,ok,feed_count,warnings=news_task.result()
  g,fx,market_warnings=market_task.result()
 warnings.extend(market_warnings)
 mode='preview' if not ok and old.get('mode')=='preview' else 'live'
 try:
  offers,deal_status=deal_task.result()
  articles=rank([a for a in articles if a['category']!='消费折扣']+offers)
  deal_status['diagnostics']=deal_diagnostics.audit(offers,articles,deal_status)
  if deal_status.get('chatgpt',{}).get('status')=='quarantined':warnings.append('Known unverified supplemental batch excluded from publication and history.')
  if deal_status['errors']:warnings.append(f"{len(deal_status['errors'])} deal sources unavailable; unverified offers are leads only.")
 except Exception as ex:
  deal_status={'observed_skus':0,'history_skus':0,'sources_ok':0,'sources_total':0,'errors':[type(ex).__name__]}
  from supplemental_deals import load
  price_only=[];extra,external_status=load(now,policy.score,price_only=price_only,include_groceries=edition_features.GROCERIES_ENABLED)
  deal_status['chatgpt']=external_status
  try:
   h=deals.load_history();deal_status['price_database']=deals.price_history.collect(h,extra+price_only,now);deals.save_history(h)
  except Exception as db_error:warnings.append('Price database update failed: '+type(db_error).__name__)
  articles=rank([a for a in articles if a['category']!='消费折扣']+extra)
  deal_status['diagnostics']=deal_diagnostics.audit(extra,articles,deal_status)
  warnings.append('Direct deal collection failed; only fresh supplemental offers may be shown.')
 # Ensure the selected offers, including source-reported references, have ledger rows.
 try:
  history=deals.load_history()
  published_prices=deals.price_history.record_published_deals(history,articles,now)
  deals.save_history(history)
  database=deal_status.setdefault('price_database',{})
  database.update(published_prices,tracked_listings=len(history),price_points=sum(len(v) for v in history.values()),days=len({day for points in history.values() for day in points}))
 except Exception as db_error:
  warnings.append('Published deal ledger update failed: '+type(db_error).__name__)
 # Keep the original headline and direct link; no news bodies or reader text.
 articles=base_reader_fields(articles,old.get('articles',[]))
 if not edition_features.GROCERIES_ENABLED:
  articles=edition_features.public_edition({'articles':articles})['articles']
 for article in articles:
  for key in ('summary','reader_kind','reader_text','reader_note','_feed_text','title_zh','_deal_description','_selection_reason','_deal_channel'):article.pop(key,None)
 data=dict(mode=mode,updated_at=now.isoformat(),gold=g,fx=fx,articles=articles,warnings=warnings,groups=policy.GROUPS,featured=policy.featured(articles),deal_status=deal_status,deal_categories=list(DEAL_CATEGORIES))
 data=edition_features.public_edition(data)
 data['features']={'groceries':edition_features.GROCERIES_ENABLED,'fuel':edition_features.FUEL_ENABLED}
 DATA.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');archive_snapshot(data);build(data)
 print(f'{len(articles)} articles, {ok}/{feed_count} feeds fetched')
if __name__=='__main__':main()
