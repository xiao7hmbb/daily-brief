"""Daily reference-rate and historical gold comparisons. Never fill missing prices."""
import datetime as dt, calendar, math, json

def back_date(day,months):
 y,m=divmod(day.year*12+day.month-1-months,12)
 return dt.date(y,m+1,min(day.day,calendar.monthrange(y,m+1)[1]))

def valid_num(x):
 try:
  n=float(x)
  return n if math.isfinite(n) and n>0 else None
 except (TypeError,ValueError):return None

def load_fx(get,today):
 start=(today-dt.timedelta(days=380)).isoformat()
 raw=json.loads(get('https://www.bankofcanada.ca/valet/observations/FXCNYCAD,FXUSDCAD/json?start_date='+start))
 rows={}
 for row in raw['observations']:
  try:
   d=dt.date.fromisoformat(row['d'])
   if d>today:continue
   c=valid_num(row.get('FXCNYCAD',{}).get('v'))
   u=valid_num(row.get('FXUSDCAD',{}).get('v'))
   if c:rows[d]={'cny':c,'usd':u}
  except (KeyError,ValueError,TypeError):continue
 if not rows:raise ValueError('No valid BoC observations')
 return rows

def changes(current,as_of,history):
 result={}
 for key,target in [('1d',as_of-dt.timedelta(days=1)),('1m',back_date(as_of,1)),('1y',back_date(as_of,12))]:
  dates=[d for d,v in history.items() if d<=target and (target-d).days<=7 and valid_num(v)]
  if not dates:continue
  chosen=max(dates);v=history[chosen]
  result[key]={'pct':round((current/v-1)*100,3),'date':chosen.isoformat()}
 return result

def cad_quote(rows,today):
 day=max(rows)
 val=rows[day]
 rate=1/val['cny']
 result={'cad_cny':round(rate,4),'cad_usd':round(1/val['usd'],4) if val.get('usd') else None,'as_of':day.isoformat(),'source':'Bank of Canada daily average','stale':(today-day).days>4,'changes':changes(rate,day,{d:1/x['cny'] for d,x in rows.items()})}
 if val.get('usd'):
  result['usd_changes']=changes(1/val['usd'],day,{d:1/x['usd'] for d,x in rows.items() if x.get('usd')})
 result['cny_history_points']=[[d.isoformat(),round(1/x['cny'],6)] for d,x in sorted(rows.items()) if x.get('cny')][-380:]
 result['usd_history_points']=[[d.isoformat(),round(1/x['usd'],6)] for d,x in sorted(rows.items()) if x.get('usd')][-380:]
 if '1d' in result['changes']:result['change_pct']=result['changes']['1d']['pct']
 return result

def gold_changes(get,g,rows,quote_date):
 raw=json.loads(get('https://xaus.com/api/v1/history'))
 if raw.get('symbol')!='XAUUSD' or raw.get('interval')!='daily':raise ValueError('Unexpected gold history schema')
 hist={}
 for p in raw['points']:
  try:
   d=dt.date.fromisoformat(p['d']); close=valid_num(p['c'])
   fx=rows.get(d,{})
   if close and fx.get('usd') and fx.get('cny') and d<quote_date:
    hist[d]=close*fx['usd']/fx['cny']/31.1034768
  except (KeyError,TypeError,ValueError):continue
 g['history_points']=[[d.isoformat(),round(v,4)] for d,v in sorted(hist.items())][-380:]
 return changes(g['cny_g'],quote_date,hist)
