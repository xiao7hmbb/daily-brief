#!/usr/bin/env python3
"""Fetch public news feeds, rank/deduplicate, and build a self-contained static page."""
import argparse, concurrent.futures, datetime as dt, email.utils, html, json, math, re, sys, unicodedata, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; DATA=ROOT/'site/data.json'; TEMPLATE=ROOT/'site/template.html'; OUTPUT=ROOT/'site/index.html'
UTC=dt.timezone.utc
CATEGORIES={
 'AI 与科技': ['(OpenAI OR ChatGPT OR AI Agent OR 人工智能) (site:reuters.com OR site:openai.com OR site:bbc.com OR site:techcrunch.com)','(OpenAI OR 人工智能 OR 智能体) (site:caixin.com OR site:zaobao.com.sg OR site:reuters.com)'],
 '半导体与 EE':['(Nvidia OR AMD OR semiconductor OR FPGA OR electrical engineering OR power grid) (site:reuters.com OR site:ieee.org OR site:nvidia.com OR site:amd.com)','(英伟达 OR 半导体 OR 芯片 OR 电力系统) (site:zaobao.com.sg OR site:caixin.com OR site:reuters.com)'],
 '宏观金融':['(Federal Reserve OR Bank of Canada OR gold OR inflation OR jobs report) (site:reuters.com OR site:federalreserve.gov OR site:bankofcanada.ca OR site:bls.gov)','(美联储 OR 黄金 OR 通胀 OR 加息 OR 加拿大央行) (site:zaobao.com.sg OR site:caixin.com OR site:reuters.com)'],
 '加拿大移民':['(IRCC OR immigration OR spousal sponsorship OR permanent resident OR citizenship) (site:canada.ca OR site:cbc.ca OR site:cicnews.com OR site:ctvnews.ca)'],
 '加拿大政策':['(Canada OR Ontario) (tariff OR policy OR budget OR trade) (site:canada.ca OR site:reuters.com OR site:cbc.ca OR site:ontario.ca)'],
 '加拿大就业':['(Ontario OR Toronto OR Canada) (employment OR hiring OR layoffs OR housing OR wages OR electricity) (site:statcan.gc.ca OR site:cbc.ca OR site:reuters.com OR site:ontario.ca OR site:ieso.ca)'],
 '国际动态':['(Canada OR United States OR China OR international) (site:reuters.com OR site:apnews.com OR site:bbc.com)','(美国 OR 加拿大 OR 中国 OR 国际经济) (site:zaobao.com.sg OR site:caixin.com OR site:reuters.com)']}
DIRECT=[('宏观金融','加拿大央行','https://www.bankofcanada.ca/content_type/press-releases/feed/'),('加拿大就业','加拿大统计局','https://www150.statcan.gc.ca/n1/rss/dai-quo/10000-eng.atom'),('AI 与科技','OpenAI','https://openai.com/news/rss.xml')]
MAX_NEWS=35; HOURS=48; PER_CATEGORY=7
def get(url):
 req=urllib.request.Request(url,headers={'User-Agent':'DailyBrief/1.0 (public RSS reader)','Accept':'application/rss+xml, application/atom+xml, application/json, text/xml, */*'})
 with urllib.request.urlopen(req,timeout=18) as response:return response.read(4_000_000)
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
def rss_url(q):return 'https://news.google.com/rss/search?'+urllib.parse.urlencode({'q':q+' when:2d','hl':'zh-CN','gl':'CA','ceid':'CA:zh-Hans'})
def parse_feed(raw,category,source,aggregated,now):
 root=ET.fromstring(raw);result=[]
 for node in root.iter():
  if node.tag.split('}')[-1] not in ('item','entry'):continue
  title=clean(val(node,'title')); date=timestamp(val(node,'pubDate','published','updated','date')); url=val(node,'link');ln=child(node,'link')
  if ln is not None and not url:url=ln.attrib.get('href','')
  if not title or not date or not url.startswith(('https://','http://')):continue
  age=(now-date).total_seconds()/3600
  if not -2<=age<=HOURS:continue
  publisher=clean(val(node,'source')) if aggregated else source
  publisher=publisher or '新闻源'
  if aggregated and title.endswith(' - '+publisher):title=title[:-len(publisher)-3]
  summary='' if aggregated else clean(val(node,'description','summary','content'))[:220]
  if summary==title:summary=''
  text=title.lower();hot=sum(2 for x in ('openai','nvidia','英伟达','芯片','ircc','spousal','团聚','interest rate','tariff','关税','失业','半导体','电力') if x in text)
  priority={'加拿大移民':5,'AI 与科技':4,'半导体与 EE':4,'宏观金融':3,'加拿大就业':3,'加拿大政策':2,'国际动态':1}[category]
  score=priority+hot+max(0,8-age/6)+(3 if not aggregated else 0)
  result.append(dict(category=category,title=title,summary=summary,source=publisher,url=url,published=date.isoformat(),score=round(score,2),aggregated=aggregated))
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
 selected=[];counts={}
 for a in sorted(items,key=lambda x:(x['score'],x['published']),reverse=True):
  c=a['category']
  if counts.get(c,0)>=PER_CATEGORY:continue
  if any(a['url']==b['url'] or similar(a['title'],b['title']) for b in selected):continue
  selected.append(a);counts[c]=counts.get(c,0)+1
  if len(selected)>=MAX_NEWS:break
 return selected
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
def build(data):
 payload=json.dumps(data,ensure_ascii=False,separators=(',',':'))
 # Explicit escaping for embedded JSON.
 payload=payload.replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
 OUTPUT.write_text(TEMPLATE.read_text(encoding='utf-8').replace('__DATA__',payload),encoding='utf-8')
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--build-only',action='store_true');args=parser.parse_args()
 old=json.loads(DATA.read_text(encoding='utf-8')) if DATA.exists() else {'articles':[],'gold':None}
 if args.build_only:build(old);return
 now=dt.datetime.now(UTC);tasks=[(c,s,u,False) for c,s,u in DIRECT]+[(c,'Google News',rss_url(q),True) for c,qs in CATEGORIES.items() for q in qs]
 warnings=[];items=[];failed=0;ok=0
 def run(task):
  c,s,u,a=task;return parse_feed(get(u),c,s,a,now)
 with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
  futures={pool.submit(run,t):t for t in tasks}
  for f in concurrent.futures.as_completed(futures):
   try:items+=f.result();ok+=1
   except Exception as ex:failed+=1;print(f'Feed failed: {futures[f][0]} ({type(ex).__name__})',file=sys.stderr)
 if failed:warnings.append(f'{failed} 个新闻源暂不可用（共 {len(tasks)} 个），覆盖可能不完整。')
 if not ok:
  articles=old['articles'];warnings.append('本次所有新闻源请求失败，保留上次新闻；请留意每条原始发布时间。')
 else:
  recent=[a for a in old['articles'] if old.get('mode')!='preview' and timestamp(a.get('published','')) and 0<=(now-timestamp(a['published'])).total_seconds()/3600<=HOURS]
  articles=rank(items+recent)
  if not articles:warnings.append('没有采集到符合近48小时筛选条件的消息。')
 try:g=gold(old.get('gold'))
 except Exception as ex:
  g=dict(old['gold'],stale=True) if old.get('gold') else None
  warnings.append('本次黄金行情未能获取或校验；如保留旧价，已标记。');print('Gold failed:',type(ex).__name__,file=sys.stderr)
 if g and g.get('stale'):warnings.append('黄金或汇率数据源提供旧值，请查看报价时间。')
 mode='preview' if not ok and old.get('mode')=='preview' else 'live'
 data=dict(mode=mode,updated_at=now.isoformat(),gold=g,articles=articles,warnings=warnings)
 DATA.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');build(data)
 print(f'{len(articles)} articles, {ok}/{len(tasks)} feeds fetched')
if __name__=='__main__':main()
