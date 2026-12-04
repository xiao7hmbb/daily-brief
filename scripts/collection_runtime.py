"""Bounded independent pools, deterministic output, real per-request outcomes."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from time import monotonic

def collect_tasks(tasks, job):
    groups={'search':2,'product':4,'feed':4}
    pools={k:ThreadPoolExecutor(max_workers=n) for k,n in groups.items()}
    results={};audit={}
    def run(task):
        start=monotonic()
        try:
            return job(task),{'status':'completed','elapsed_ms':round((monotonic()-start)*1000)}
        except Exception as exc:
            return None,{'status':'failed','elapsed_ms':round((monotonic()-start)*1000),
                         'error':type(exc).__name__+(' '+str(exc.code) if hasattr(exc,'code') else '')}
    try:
        futures={pools[t[0] if t[0] in groups else 'feed'].submit(run,t):t for t in tasks}
        for f in as_completed(futures):
            t=futures[f];key=t[:2]
            result,row=f.result();audit[key]=row
            if row['status']=='completed':results[key]=result
    finally:
        for pool in pools.values():pool.shutdown(wait=True)
    return ({t[:2]:results[t[:2]] for t in tasks if t[:2] in results},
            {t[:2]:audit[t[:2]] for t in tasks})
