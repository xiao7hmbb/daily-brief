"""Opt-in lead discovery; only independently observed merchant prices enter history.
No catalogue mirroring. Both providers and each retailer require approved use.
"""
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime as dt
import json
import os
import re
import time
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from urllib.parse import urlsplit, urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from urllib.robotparser import RobotFileParser

from supplemental_deals import DOMAINS, normalize
from price_history import canonical, valid_gtin
from deal_categories import classify
from edition_features import is_grocery
import edition_features
from supplemental_deals import GROCERS

MCP = 'https://api.lowvyn.com/mcp'
SUBREDDITS = ('bapcsalescanada', 'ShopCanada')
USER_AGENT = 'DailyBrief/1.0 (independent price verification)'
MAX_LEADS = 20
MAX_BYTES = 2_000_000
MARKETPLACES = {'Amazon Canada', 'Walmart Canada', 'Newegg Canada'}
SELLERS = {'Amazon Canada': {'amazon.ca','amazon canada','amazon.com.ca, inc.'},
           'Walmart Canada': {'walmart','walmart canada','walmart.ca'},
           'Newegg Canada': {'newegg','newegg canada','newegg.ca'}}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def request(url, data=None, headers=None):
    """Bounded requests; redirects, 429 and other errors fail closed."""
    h = {'User-Agent': USER_AGENT, **(headers or {})}
    with build_opener(NoRedirect()).open(Request(url, data=data, headers=h), timeout=10) as r:
        body = r.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError('response too large')
        return body.decode('utf-8'), r.headers

def merchant(url):
    try:
        p = urlsplit(url)
        if p.scheme != 'https' or p.username or p.password or p.port not in (443,None) or not p.path or p.path == '/':
            return None
        for name, hosts in DOMAINS.items():
            if any(p.hostname == h or p.hostname.endswith('.'+h) for h in hosts):
                if name in ('Apple Canada','IKEA Canada') and not re.match(r'^/ca(?:/|$)|^/ca-en(?:/|$)',p.path,re.I):
                    return None
                return name
    except (ValueError, AttributeError):
        pass
    return None

def grocery_link(url):
    grocery_only = GROCERS - {'Walmart Canada', 'Costco Canada'}
    try:
        return merchant(url) in grocery_only or bool(re.search(r'/(?:grocery|groceries|food|produce)(?:[-/]|$)', urlsplit(url).path, re.I))
    except (ValueError, TypeError):
        return False


def strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from strings(v)

def lead_urls(obj):
    """Extract direct merchant links only; never copy third-party prices."""
    seen = set()
    for s in strings(obj):
        for url in re.findall(r'https://[^\s"<>\\]+', s):
            url = url.rstrip('.,;)]}')
            if merchant(url) and url not in seen:
                seen.add(url)
                yield url

def rpc_payload(body, request_id):
    if body.lstrip().startswith('{'):
        messages = [json.loads(body)]
    else:
        messages = []
        for line in body.splitlines():
            if line.startswith('data:'):
                messages.append(json.loads(line[5:].strip()))
    for msg in messages:
        if msg.get('id') == request_id:
            if 'error' in msg:
                raise ValueError('MCP RPC error')
            return msg['result']
    raise ValueError('missing MCP response')

def lowvyn_leads():
    headers = {'Accept':'application/json, text/event-stream','Content-Type':'application/json'}
    def call(method, params, rid=None):
        payload = {'jsonrpc':'2.0','method':method,'params':params}
        if rid is not None:
            payload['id'] = rid
        body, reply = request(MCP, json.dumps(payload).encode(), headers)
        if reply.get('Mcp-Session-Id'):
            headers['Mcp-Session-Id'] = reply['Mcp-Session-Id']
        return rpc_payload(body, rid) if rid is not None else None
    init = call('initialize', {'protocolVersion':'2025-03-26','capabilities':{},
                'clientInfo':{'name':'DailyBrief','version':'1.0'}}, 1)
    headers['MCP-Protocol-Version'] = init['protocolVersion']
    call('notifications/initialized', {})
    tools = call('tools/list', {}, 2).get('tools',[])
    tool = next((t for t in tools if t.get('name') == 'get_deals'),None)
    if not tool:
        raise ValueError('get_deals not exposed')
    schema = tool.get('inputSchema',{})
    if schema.get('required'):
        raise ValueError('get_deals requires arguments; review current schema')
    args = {}
    props = schema.get('properties',{})
    if props.get('limit',{}).get('type') == 'integer':
        args['limit'] = min(MAX_LEADS,props['limit'].get('maximum',MAX_LEADS))
    result = call('tools/call', {'name':'get_deals','arguments':args}, 3)
    if result.get('isError'):
        raise ValueError('Lowvyn tool error')
    return [(u,None) for u in list(lead_urls(result))[:MAX_LEADS]]

def reddit_leads():
    """Approved app-only OAuth access, not RSS or unauthorized scraping."""
    cid, secret = os.environ['REDDIT_CLIENT_ID'], os.environ['REDDIT_CLIENT_SECRET']
    basic = base64.b64encode((cid+':'+secret).encode()).decode()
    body,_ = request('https://www.reddit.com/api/v1/access_token',
                     b'grant_type=client_credentials',
                     {'Authorization':'Basic '+basic,'Content-Type':'application/x-www-form-urlencoded'})
    token = json.loads(body)['access_token']
    result = []
    cutoff = dt.datetime.now(dt.timezone.utc).timestamp()-48*3600
    for sub in SUBREDDITS:
        body,_ = request('https://oauth.reddit.com/r/'+sub+'/new?'+urlencode({'limit':10,'raw_json':1}),
                         headers={'Authorization':'Bearer '+token})
        for child in json.loads(body)['data']['children']:
            p = child['data']
            if p.get('created_utc',0) < cutoff or p.get('stickied'):
                continue
            permalink = p.get('permalink','')
            if not re.fullmatch(r'/r/(?:bapcsalescanada|ShopCanada)/comments/[a-z0-9]+/[^?#]*',permalink,re.I):
                continue
            for url in lead_urls([p.get('url_overridden_by_dest',''),p.get('url','')]):
                result.append((url,'https://www.reddit.com'+permalink))
    return result[:MAX_LEADS]

class StructuredData(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.parts = []
        self.objects = []
    def handle_starttag(self, tag, attrs):
        if tag == 'script' and dict(attrs).get('type','').lower() == 'application/ld+json':
            self.active = True
            self.parts = []
    def handle_data(self, data):
        if self.active:
            self.parts.append(data)
    def handle_endtag(self, tag):
        if tag == 'script' and self.active:
            self.active = False
            try:
                self.objects.append(json.loads(''.join(self.parts)))
            except ValueError:
                pass

def nodes(obj):
    if isinstance(obj,dict):
        yield obj
        for value in obj.values():
            yield from nodes(value)
    elif isinstance(obj,list):
        for value in obj:
            yield from nodes(value)

def typed(node, name):
    types = node.get('@type',[])
    return any(str(t).rsplit('/',1)[-1] == name for t in (types if isinstance(types,list) else [types]))

def money(value):
    try:
        if isinstance(value,bool):
            return None
        v = Decimal(str(value))
        return v.quantize(Decimal('.01')) if v.is_finite() and v>0 else None
    except (InvalidOperation, ValueError):
        return None

def quote_from_html(html, url, now):
    """Conservative single-product, single-offer JSON-LD extraction."""
    retailer = merchant(url)
    if not retailer:
        raise ValueError('unsupported retailer')
    parser = StructuredData()
    parser.feed(html)
    products = [p for p in nodes(parser.objects) if typed(p,'Product')]
    if len(products) != 1:
        raise ValueError('ambiguous product')
    product = products[0]
    offer = product.get('offers')
    if isinstance(offer,list) and len(offer)==1:
        offer = offer[0]
    if not isinstance(offer,dict) or not typed(offer,'Offer'):
        raise ValueError('ambiguous offer')
    if offer.get('priceCurrency') != 'CAD':
        raise ValueError('not explicit CAD')
    seller = offer.get('seller')
    seller = seller.get('name','') if isinstance(seller,dict) else ''
    if retailer in MARKETPLACES and seller.casefold() not in SELLERS[retailer]:
        raise ValueError('marketplace seller unclear')
    if offer.get('availability','').rsplit('/',1)[-1] != 'InStock':
        raise ValueError('stock not explicitly available')
    if any(offer.get(k) for k in ('eligibleCustomerType','eligibleQuantity','eligibleRegion','validForMemberTier','membershipPointsEarned','priceCurrencyConversion')):
        raise ValueError('conditions unclear')
    expiry = offer.get('priceValidUntil')
    end = None
    if expiry:
        if not isinstance(expiry,str):
            raise ValueError('invalid expiry')
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}',expiry):
            # A date-only expiry is usable while clearly current, but do not
            # invent the store time zone or precise expiry timestamp.
            if dt.date.fromisoformat(expiry) <= now.astimezone(dt.timezone.utc).date():
                raise ValueError('expired or ambiguous expiry')
        else:
            end = dt.datetime.fromisoformat(expiry.replace('Z','+00:00'))
            if end.tzinfo is None or end <= now:
                raise ValueError('expired or ambiguous expiry')
    price = money(offer.get('price'))
    specs = offer.get('priceSpecification',[])
    specs = specs if isinstance(specs,list) else [specs]
    refs = {money(s.get('price')) for s in specs if isinstance(s,dict)
            and s.get('priceCurrency')=='CAD'
            and s.get('priceType','').rsplit('/',1)[-1] in ('ListPrice','StrikethroughPrice')
            and not any(s.get(k) for k in ('validForMemberTier','eligibleQuantity','eligibleCustomerType','eligibleRegion'))}
    if len(refs)!=1 or None in refs or not price:
        raise ValueError('missing or ambiguous explicit reference price')
    regular = next(iter(refs))
    if regular <= price or (regular-price)/regular <= Decimal('.15'):
        raise ValueError('discount <=15%')
    title = product.get('name')
    if not isinstance(title,str) or not classify(title):
        raise ValueError('unsupported category')
    condition = offer.get('itemCondition','').rsplit('/',1)[-1]
    condition = {'NewCondition':'new','RefurbishedCondition':'refurbished'}.get(condition)
    if not condition:
        raise ValueError('condition unclear')
    quote = dict(title=title,retailer=retailer,url=url,currency='CAD',
                price=float(price),regular_price=float(regular),saving_cad=float(regular-price),
                observed_at=now.isoformat(),availability='in_stock',condition=condition,
                evidence='Merchant single-product JSON-LD: CAD '+str(price)+
                ' current and CAD '+str(regular)+' explicit list/strikethrough price; in stock.' +
                (' Source expiry: '+expiry+'.' if expiry else ' No expiry supplied.'))
    sku=product.get('sku')
    if isinstance(sku,str) and re.fullmatch(r'[A-Za-z0-9-]{3,40}',sku):
        quote['sku']=sku
    for field in ('gtin','gtin8','gtin12','gtin13','gtin14'):
        gtin=valid_gtin(str(product.get(field,'')))
        if gtin:
            quote['gtin']=gtin
            break
    if retailer in MARKETPLACES:
        quote['seller']=retailer
    if end:
        quote['expires_at'] = end.isoformat()
    return quote

def verify(url, now, approved):
    retailer = merchant(url)
    if retailer not in approved:
        raise ValueError('retailer automated-access approval not configured')
    p = urlsplit(url)
    body,_ = request('https://'+p.netloc+'/robots.txt')
    robots = RobotFileParser()
    robots.parse(body.splitlines())
    if not robots.can_fetch(USER_AGENT,url):
        raise ValueError('robots restriction')
    # Honor advertised pacing; never bypass a slow or restricted host.
    rate = robots.request_rate(USER_AGENT)
    delay = max(1,robots.crawl_delay(USER_AGENT) or 0,rate.seconds/rate.requests if rate and rate.requests else 0)
    if delay > 15:
        raise ValueError('retailer crawl delay exceeds pilot budget')
    time.sleep(delay)
    body,_ = request(url)
    return quote_from_html(body,url,dt.datetime.now(dt.timezone.utc))

def collect(now, score, public_leads=None):
    """Parallel provider discovery, then independent bounded merchant verification."""
    approved = {x.strip() for x in os.getenv('DEAL_DISCOVERY_APPROVED_RETAILERS','').split(',') if x.strip()}
    jobs=[('Lowvyn','LOWVYN_DISCOVERY_APPROVED',lowvyn_leads),('Reddit','REDDIT_DISCOVERY_APPROVED',reddit_leads)]
    diagnostics={name:{'status':'not authorized','discovered':0,'examined':0,'accepted':0,'rejected':{}} for name,_,_ in jobs}
    diagnostics['Public index']={'status':'searched','discovered':len(public_leads or []),'examined':0,'accepted':0,'rejected':{}}
    leads_by_source={'Public index':public_leads or []}
    def reject(name,reason):
        row=diagnostics[name]['rejected'];row[reason]=row.get(reason,0)+1
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures={pool.submit(fn):name for name,flag,fn in jobs if os.getenv(flag)=='1'}
        for f in as_completed(futures):
            name=futures[f];row=diagnostics[name]
            try:
                leads=f.result();leads_by_source[name]=leads
                row.update(status='searched',discovered=len(leads))
            except Exception as exc:
                row['status']='failed'
                row['error']=type(exc).__name__+(' '+str(exc.code) if isinstance(exc,HTTPError) else '')
    queue=[];seen_urls=set();seen_retailers=set()
    for name in ('Lowvyn','Reddit','Public index'):
        for url,origin in leads_by_source.get(name,[]):
            retailer=merchant(url)
            if not retailer:reject(name,'unsupported direct merchant link');continue
            if not edition_features.GROCERIES_ENABLED and grocery_link(url):continue
            key=canonical(url)
            if key in seen_urls or retailer in seen_retailers:
                reject(name,'duplicate or per-retailer request budget');continue
            if retailer not in approved:reject(name,'retailer not approved');continue
            if len(queue)>=MAX_LEADS:reject(name,'global pilot budget');continue
            seen_urls.add(key);seen_retailers.add(retailer);queue.append((name,url,origin))
    def fetch(t):
        name,url,origin=t
        quote=verify(url,now,approved)
        reasons=[]
        a=normalize(quote,dt.datetime.now(dt.timezone.utc),score,reasons)
        if not a:raise ValueError('import validation: '+','.join(reasons))
        if not edition_features.GROCERIES_ENABLED and is_grocery(a['deal']):
            raise ValueError('grocery collection disabled')
        a['_deal_channel']=name+' discovery / retailer verification'
        a['deal'].update(discovery_source=name,kind='Retailer product page',verified=True,
                         verification='Independent merchant structured price; check checkout',
                         price_basis='Merchant JSON-LD current and explicit reference price')
        if origin:a['deal']['discovery_url']=origin
        a['score']=score('消费折扣',a['title'],a['source'],0,deal=a['deal'])
        return a
    results={}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures={pool.submit(fetch,t):i for i,t in enumerate(queue)}
        for f in as_completed(futures):
            i=futures[f];name=queue[i][0];diagnostics[name]['examined']+=1
            try:results[i]=f.result();diagnostics[name]['accepted']+=1
            except Exception as exc:reject(name,(str(exc) if isinstance(exc,ValueError) else type(exc).__name__)[:180])
    return [results[i] for i in sorted(results)],diagnostics
